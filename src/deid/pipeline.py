"""Main pipeline orchestrator — ties detection, transformation, and mapping together."""

from __future__ import annotations

import uuid
from pathlib import Path

from deid.audit.logger import AuditLog, file_hash
from deid.detector.engine import PhiDetector
from deid.mapping.store import MappingStore
from deid.parsers.base import BaseParser, TextSegment
from deid.transformer.engine import Transformer


def _detect_format(path: Path, hint: str) -> str:
    """Auto-detect file format from extension."""
    if hint != "auto":
        return hint
    ext = path.suffix.lower()
    format_map = {
        ".txt": "text",
        ".csv": "csv",
        ".json": "json",
        ".ndjson": "json",
        ".hl7": "hl7",
    }
    detected = format_map.get(ext, "text")

    # For JSON files, check if it's FHIR by looking for resourceType
    if detected == "json":
        import json
        try:
            data = json.loads(path.read_text())
            if isinstance(data, dict) and "resourceType" in data:
                return "fhir"
        except (json.JSONDecodeError, OSError):
            pass

    return detected


def _get_parser(fmt: str) -> BaseParser:
    """Get the appropriate parser for a format."""
    if fmt == "csv":
        from deid.parsers.csv_parser import CsvParser
        return CsvParser()
    elif fmt == "json":
        from deid.parsers.json_parser import JsonParser
        return JsonParser()
    elif fmt == "fhir":
        from deid.parsers.fhir import FhirParser
        return FhirParser()
    elif fmt == "hl7":
        from deid.parsers.hl7 import Hl7Parser
        return Hl7Parser()
    else:
        from deid.parsers.text import TextParser
        return TextParser()


def run_pipeline(
    input_path: Path,
    output_path: Path,
    mapping_path: Path,
    format_hint: str = "auto",
    mode: str = "pseudonymize",
    score_threshold: float = 0.35,
    seed: int | None = None,
    date_shift_days: int = 0,
    encryption_key: bytes | None = None,
    custom_patterns: list[dict] | None = None,
) -> dict:
    """Run the full de-identification pipeline on a file."""
    fmt = _detect_format(input_path, format_hint)
    parser = _get_parser(fmt)
    detector = PhiDetector(score_threshold=score_threshold, custom_patterns=custom_patterns)
    transformer = Transformer(mode=mode, seed=seed, date_shift_days=date_shift_days)

    # Parse input into segments
    segments = parser.parse(input_path)

    # Detect and transform PHI in each segment
    total_entities = 0
    all_mappings = []

    for segment in segments:
        if segment.known_phi_type is not None:
            # Structured field with known PHI type — transform directly
            replacement = transformer.transform_value(segment.known_phi_type, segment.text)
            all_mappings.append({
                "original": segment.text,
                "replacement": replacement,
                "entity_type": segment.known_phi_type,
                "score": 1.0,
            })
            segment.text = replacement
            total_entities += 1
        else:
            # Free text — run NER detection
            entities = detector.detect(segment.text)
            total_entities += len(entities)

            if entities:
                transformed_text, mappings = transformer.transform(segment.text, entities)
                segment.text = transformed_text
                all_mappings.extend(mappings)

    # Reconstruct output
    result_text = parser.reconstruct(input_path, segments)

    # Save output
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(result_text)

    # Save mappings
    session_id = str(uuid.uuid4())
    store = MappingStore(mapping_path, encryption_key=encryption_key)
    store.save_mappings(session_id, all_mappings)
    store.close()

    # Audit log
    audit_path = mapping_path.parent / "audit.db"
    audit = AuditLog(audit_path)
    audit.log_operation(
        session_id=session_id,
        operation="de-identify",
        input_path=str(input_path),
        output_path=str(output_path),
        input_hash=file_hash(input_path),
        output_hash=file_hash(output_path),
        entities_found=total_entities,
        entities_transformed=len(all_mappings),
        mode=mode,
        encrypted=encryption_key is not None,
    )
    audit.close()

    return {
        "session_id": session_id,
        "entities_found": total_entities,
        "entities_transformed": len(all_mappings),
        "input_path": str(input_path),
        "output_path": str(output_path),
        "mapping_path": str(mapping_path),
    }
