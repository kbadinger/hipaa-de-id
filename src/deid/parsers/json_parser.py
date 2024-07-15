"""JSON parser — walks JSON structures and extracts string values for PHI detection."""

from __future__ import annotations

import json
from pathlib import Path

from deid.parsers.base import BaseParser, TextSegment

# JSON keys that are likely PHI (case-insensitive substring match)
PHI_KEY_HINTS = [
    "name", "first_name", "last_name", "patient", "dob", "date_of_birth",
    "birth", "ssn", "social", "mrn", "medical_record", "phone", "fax",
    "email", "address", "street", "city", "zip", "postal",
    "license", "account", "insurance", "beneficiary", "ip_address",
    "contact", "emergency", "provider", "physician", "note", "notes",
    "text", "narrative", "description", "comment", "diagnosis",
]


def _is_phi_key(key: str) -> bool:
    normalized = key.lower().replace(" ", "_").replace("-", "_")
    return any(hint in normalized for hint in PHI_KEY_HINTS)


class JsonParser(BaseParser):
    """Parses JSON files, extracting string values for PHI detection."""

    def __init__(self, scan_all: bool = False):
        self._scan_all = scan_all

    def parse(self, path: Path) -> list[TextSegment]:
        data = json.loads(path.read_text())
        segments = []
        self._walk(data, "$", segments)
        return segments

    def _walk(self, obj, path: str, segments: list[TextSegment]):
        if isinstance(obj, dict):
            for key, value in obj.items():
                child_path = f"{path}.{key}"
                if isinstance(value, str) and value.strip():
                    if self._scan_all or _is_phi_key(key):
                        segments.append(TextSegment(
                            text=value,
                            source_key=child_path,
                            metadata={"json_path": child_path},
                        ))
                else:
                    self._walk(value, child_path, segments)
        elif isinstance(obj, list):
            for idx, item in enumerate(obj):
                self._walk(item, f"{path}[{idx}]", segments)

    def reconstruct(self, path: Path, segments: list[TextSegment]) -> str:
        data = json.loads(path.read_text())

        # Build lookup: json_path -> transformed text
        lookup = {seg.metadata["json_path"]: seg.text for seg in segments}

        self._apply(data, "$", lookup)
        return json.dumps(data, indent=2, ensure_ascii=False)

    def _apply(self, obj, path: str, lookup: dict[str, str]):
        if isinstance(obj, dict):
            for key in obj:
                child_path = f"{path}.{key}"
                if child_path in lookup:
                    obj[key] = lookup[child_path]
                else:
                    self._apply(obj[key], child_path, lookup)
        elif isinstance(obj, list):
            for idx, item in enumerate(obj):
                self._apply(item, f"{path}[{idx}]", lookup)
