"""LLM proxy server — strips PHI from requests, re-identifies in responses.

Sits between your app and the LLM API (OpenAI-compatible or Anthropic).
Intercepts messages, de-identifies PHI, forwards to the real API,
then re-identifies PHI in the response before returning it.

Supports both non-streaming and streaming (SSE) responses.

Usage:
    deid proxy --target https://api.openai.com --port 8080
    Then point your app at http://localhost:8080 instead of the real API.
"""

from __future__ import annotations

import json
import logging
from http.server import HTTPServer, BaseHTTPRequestHandler
from pathlib import Path

import httpx

from deid.detector.engine import PhiDetector
from deid.mapping.store import MappingStore
from deid.transformer.engine import Transformer

logger = logging.getLogger(__name__)


class DeidProxyHandler(BaseHTTPRequestHandler):
    """HTTP handler that de-identifies request bodies and re-identifies responses."""

    # These are set by the factory function
    target_url: str = ""
    detector: PhiDetector = None
    transformer: Transformer = None
    mapping_store: MappingStore = None
    verbose: bool = False

    def do_POST(self):
        self._proxy_request("POST")

    def do_GET(self):
        self._proxy_request("GET")

    def do_OPTIONS(self):
        self.send_response(200)
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "*")
        self.end_headers()

    def _proxy_request(self, method: str):
        # Read request body
        content_length = int(self.headers.get("Content-Length", 0))
        body = self.rfile.read(content_length) if content_length > 0 else b""

        # Forward headers
        forward_headers = {}
        for key in self.headers:
            if key.lower() not in ("host", "content-length", "transfer-encoding"):
                forward_headers[key] = self.headers[key]

        # De-identify request body
        deid_body = body
        is_streaming = False
        if body and self._is_json_content():
            try:
                data = json.loads(body)
                is_streaming = data.get("stream", False)
                deid_data = self._deid_request(data)
                deid_body = json.dumps(deid_data).encode()
            except (json.JSONDecodeError, Exception) as e:
                logger.warning(f"Failed to de-identify request: {e}")

        target = f"{self.target_url}{self.path}"
        if self.verbose:
            logger.info(f"Proxying {method} {self.path} -> {target} (stream={is_streaming})")

        if is_streaming:
            self._proxy_streaming(method, target, forward_headers, deid_body)
        else:
            self._proxy_buffered(method, target, forward_headers, deid_body)

    def _proxy_buffered(self, method: str, target: str, headers: dict, body: bytes):
        """Non-streaming: buffer full response, re-identify, return."""
        try:
            with httpx.Client(timeout=120.0) as client:
                response = client.request(method=method, url=target, headers=headers, content=body)
        except Exception as e:
            self.send_error(502, f"Upstream error: {e}")
            return

        response_body = response.content
        if response.headers.get("content-type", "").startswith("application/json"):
            try:
                resp_data = json.loads(response_body)
                reid_data = self._reid_response(resp_data)
                response_body = json.dumps(reid_data).encode()
            except (json.JSONDecodeError, Exception) as e:
                logger.warning(f"Failed to re-identify response: {e}")

        self.send_response(response.status_code)
        for key, value in response.headers.items():
            if key.lower() not in ("content-length", "transfer-encoding", "content-encoding"):
                self.send_header(key, value)
        self.send_header("Content-Length", str(len(response_body)))
        self.end_headers()
        self.wfile.write(response_body)

    def _proxy_streaming(self, method: str, target: str, headers: dict, body: bytes):
        """Streaming: forward SSE chunks, re-identifying text deltas in each chunk."""
        try:
            with httpx.Client(timeout=120.0) as client:
                with client.stream(method=method, url=target, headers=headers, content=body) as response:
                    # Send response headers
                    self.send_response(response.status_code)
                    for key, value in response.headers.items():
                        if key.lower() not in ("content-length", "transfer-encoding", "content-encoding"):
                            self.send_header(key, value)
                    self.send_header("Transfer-Encoding", "chunked")
                    self.end_headers()

                    # Stream chunks
                    for line in response.iter_lines():
                        if not line:
                            self._send_chunk(b"\n")
                            continue

                        processed = self._process_sse_line(line)
                        self._send_chunk(processed.encode() + b"\n")

                    # End chunked transfer
                    self.wfile.write(b"0\r\n\r\n")
                    self.wfile.flush()

        except Exception as e:
            logger.warning(f"Streaming error: {e}")
            self.send_error(502, f"Upstream streaming error: {e}")

    def _send_chunk(self, data: bytes):
        """Send a single HTTP chunked-transfer chunk."""
        self.wfile.write(f"{len(data):x}\r\n".encode())
        self.wfile.write(data)
        self.wfile.write(b"\r\n")
        self.wfile.flush()

    def _process_sse_line(self, line: str) -> str:
        """Process a single SSE line, re-identifying any text content."""
        if not line.startswith("data: "):
            return line

        data_str = line[6:]
        if data_str.strip() == "[DONE]":
            return line

        try:
            data = json.loads(data_str)
            reid_data = self._reid_sse_chunk(data)
            return f"data: {json.dumps(reid_data)}"
        except (json.JSONDecodeError, Exception):
            return line

    def _reid_sse_chunk(self, data: dict) -> dict:
        """Re-identify PHI in an SSE streaming chunk.

        OpenAI format: {"choices": [{"delta": {"content": "..."}}]}
        Anthropic format: {"type": "content_block_delta", "delta": {"text": "..."}}
        """
        # OpenAI streaming
        if "choices" in data:
            for choice in data["choices"]:
                delta = choice.get("delta", {})
                if isinstance(delta.get("content"), str):
                    delta["content"] = self._reid_text(delta["content"])

        # Anthropic streaming
        if data.get("type") == "content_block_delta":
            delta = data.get("delta", {})
            if isinstance(delta.get("text"), str):
                delta["text"] = self._reid_text(delta["text"])

        return data

    def _is_json_content(self) -> bool:
        ct = self.headers.get("Content-Type", "")
        return "json" in ct

    def _deid_request(self, data: dict) -> dict:
        """De-identify PHI in LLM API request messages."""
        if "messages" in data:
            for msg in data["messages"]:
                if isinstance(msg.get("content"), str):
                    msg["content"] = self._deid_text(msg["content"])
                elif isinstance(msg.get("content"), list):
                    for part in msg["content"]:
                        if isinstance(part, dict) and part.get("type") == "text":
                            part["text"] = self._deid_text(part["text"])

        if "prompt" in data and isinstance(data["prompt"], str):
            data["prompt"] = self._deid_text(data["prompt"])

        if "input" in data and isinstance(data["input"], str):
            data["input"] = self._deid_text(data["input"])

        return data

    def _reid_response(self, data: dict) -> dict:
        """Re-identify PHI in a non-streaming LLM API response."""
        if "choices" in data:
            for choice in data["choices"]:
                msg = choice.get("message", {})
                if isinstance(msg.get("content"), str):
                    msg["content"] = self._reid_text(msg["content"])
                if isinstance(choice.get("text"), str):
                    choice["text"] = self._reid_text(choice["text"])

        if "content" in data and isinstance(data["content"], list):
            for block in data["content"]:
                if isinstance(block, dict) and block.get("type") == "text":
                    block["text"] = self._reid_text(block["text"])

        return data

    def _deid_text(self, text: str) -> str:
        """De-identify a text string."""
        entities = self.detector.detect(text)
        if not entities:
            return text
        transformed, mappings = self.transformer.transform(text, entities)
        self.mapping_store.save_mappings("proxy", mappings)
        if self.verbose:
            logger.info(f"De-identified {len(entities)} entities")
        return transformed

    def _reid_text(self, text: str) -> str:
        """Re-identify a text string."""
        return self.mapping_store.re_identify(text, session_id="proxy")

    def log_message(self, format, *args):
        if self.verbose:
            logger.info(format % args)


def create_proxy_server(
    target_url: str,
    port: int = 8080,
    mapping_path: Path = Path("data/proxy_mappings.db"),
    encryption_key: bytes | None = None,
    mode: str = "pseudonymize",
    score_threshold: float = 0.35,
    verbose: bool = False,
) -> HTTPServer:
    """Create and configure the de-identification proxy server."""
    mapping_path.parent.mkdir(parents=True, exist_ok=True)

    detector = PhiDetector(score_threshold=score_threshold)
    transformer = Transformer(mode=mode)
    store = MappingStore(mapping_path, encryption_key=encryption_key)

    handler = type("ConfiguredHandler", (DeidProxyHandler,), {
        "target_url": target_url.rstrip("/"),
        "detector": detector,
        "transformer": transformer,
        "mapping_store": store,
        "verbose": verbose,
    })

    server = HTTPServer(("0.0.0.0", port), handler)
    return server
