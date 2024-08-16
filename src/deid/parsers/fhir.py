"""FHIR R4 parser — walks FHIR Bundle/Resource JSON and extracts PHI fields."""

from __future__ import annotations

import json
from pathlib import Path

from deid.parsers.base import BaseParser, TextSegment

# Map FHIR field path patterns to PHI entity types for direct transformation.
# When we know from the FHIR schema that a field IS PHI, we tag it so the
# pipeline transforms it directly without relying on NER score.
FHIR_PHI_FIELDS: dict[str, list[tuple[str, str]]] = {
    "Patient": [
        ("name.*.given.*", "PERSON"),
        ("name.*.family", "PERSON"),
        ("name.*.text", "PERSON"),
        ("name.*.prefix.*", "PERSON"),
        ("name.*.suffix.*", "PERSON"),
        ("telecom.*.value", None),  # None = auto-detect (could be phone, email, etc.)
        ("birthDate", "DATE_TIME"),
        ("address.*.line.*", "LOCATION"),
        ("address.*.city", "LOCATION"),
        ("address.*.district", "LOCATION"),
        ("address.*.postalCode", "ZIP_CODE"),
        ("address.*.text", "LOCATION"),
        ("identifier.*.value", None),  # auto-detect (MRN, SSN, etc.)
        ("contact.*.name.given.*", "PERSON"),
        ("contact.*.name.family", "PERSON"),
        ("contact.*.name.text", "PERSON"),
        ("contact.*.telecom.*.value", None),
        ("contact.*.address.line.*", "LOCATION"),
        ("contact.*.address.city", "LOCATION"),
        ("contact.*.address.postalCode", "ZIP_CODE"),
    ],
    "Practitioner": [
        ("name.*.given.*", "PERSON"),
        ("name.*.family", "PERSON"),
        ("name.*.text", "PERSON"),
        ("telecom.*.value", None),
        ("address.*.line.*", "LOCATION"),
        ("address.*.city", "LOCATION"),
        ("address.*.postalCode", "ZIP_CODE"),
        ("identifier.*.value", None),
        ("birthDate", "DATE_TIME"),
    ],
    "RelatedPerson": [
        ("name.*.given.*", "PERSON"),
        ("name.*.family", "PERSON"),
        ("name.*.text", "PERSON"),
        ("telecom.*.value", None),
        ("address.*.line.*", "LOCATION"),
        ("address.*.city", "LOCATION"),
        ("address.*.postalCode", "ZIP_CODE"),
        ("birthDate", "DATE_TIME"),
    ],
    "Organization": [
        ("telecom.*.value", None),
        ("address.*.line.*", "LOCATION"),
        ("address.*.city", "LOCATION"),
        ("address.*.postalCode", "ZIP_CODE"),
    ],
    "Location": [
        ("telecom.*.value", None),
        ("address.line.*", "LOCATION"),
        ("address.city", "LOCATION"),
        ("address.postalCode", "ZIP_CODE"),
        ("address.text", "LOCATION"),
    ],
}

# Resource types whose specific text fields should be scanned with full NER
FREE_TEXT_FIELDS = {
    "DiagnosticReport": ["conclusion", "text"],
    "DocumentReference": ["description", "content"],
    "ClinicalImpression": ["summary", "description"],
    "Composition": ["title"],
}

# Narrative div present in most resources
NARRATIVE_FIELDS = ["text.div"]


class FhirParser(BaseParser):
    """Parses FHIR R4 JSON (Bundle or single Resource)."""

    def parse(self, path: Path) -> list[TextSegment]:
        data = json.loads(path.read_text())
        segments = []

        if data.get("resourceType") == "Bundle":
            for idx, entry in enumerate(data.get("entry", [])):
                resource = entry.get("resource", {})
                self._extract_from_resource(resource, f"$.entry[{idx}].resource", segments)
        else:
            self._extract_from_resource(data, "$", segments)

        return segments

    def _extract_from_resource(self, resource: dict, base_path: str, segments: list[TextSegment]):
        resource_type = resource.get("resourceType", "")

        # Extract known PHI fields with type hints
        phi_fields = FHIR_PHI_FIELDS.get(resource_type, [])
        for field_path, phi_type in phi_fields:
            self._extract_field(resource, field_path, base_path, segments, phi_type)

        # Extract narrative text (auto-detect PHI)
        for field_path in NARRATIVE_FIELDS:
            self._extract_field(resource, field_path, base_path, segments, None)

        # For free-text resources, scan specific text fields with full NER
        free_text_keys = FREE_TEXT_FIELDS.get(resource_type, [])
        for key in free_text_keys:
            if key in resource and isinstance(resource[key], str) and resource[key].strip():
                json_path = f"{base_path}.{key}"
                segments.append(TextSegment(
                    text=resource[key],
                    source_key=json_path,
                    metadata={"json_path": json_path, "resource_type": resource_type},
                    known_phi_type=None,  # full NER scan
                ))

    def _extract_field(
        self, obj: dict | list, path: str, base_path: str,
        segments: list[TextSegment], phi_type: str | None,
    ):
        """Walk a dotted path with wildcard support (e.g., 'name.*.given.*')."""
        parts = path.split(".", 1)
        key = parts[0]
        remaining = parts[1] if len(parts) > 1 else None

        if key == "*":
            if isinstance(obj, list):
                for idx, item in enumerate(obj):
                    child_path = f"{base_path}[{idx}]"
                    if remaining:
                        self._extract_field(item, remaining, child_path, segments, phi_type)
                    elif isinstance(item, str) and item.strip():
                        segments.append(TextSegment(
                            text=item,
                            source_key=child_path,
                            metadata={"json_path": child_path},
                            known_phi_type=phi_type,
                        ))
            elif isinstance(obj, dict) and remaining:
                # Wildcard on a dict — skip this level, continue with remaining
                self._extract_field(obj, remaining, base_path, segments, phi_type)
            return

        if not isinstance(obj, dict) or key not in obj:
            return

        value = obj[key]
        child_path = f"{base_path}.{key}"

        if remaining:
            if isinstance(value, list):
                if remaining == "*":
                    # Terminal wildcard on a list — extract each string element directly
                    for idx, item in enumerate(value):
                        if isinstance(item, str) and item.strip():
                            item_path = f"{child_path}[{idx}]"
                            segments.append(TextSegment(
                                text=item,
                                source_key=item_path,
                                metadata={"json_path": item_path},
                                known_phi_type=phi_type,
                            ))
                else:
                    for idx, item in enumerate(value):
                        self._extract_field(item, remaining, f"{child_path}[{idx}]", segments, phi_type)
            elif isinstance(value, dict):
                self._extract_field(value, remaining, child_path, segments, phi_type)
        else:
            if isinstance(value, str) and value.strip():
                segments.append(TextSegment(
                    text=value,
                    source_key=child_path,
                    metadata={"json_path": child_path},
                    known_phi_type=phi_type,
                ))

    def reconstruct(self, path: Path, segments: list[TextSegment]) -> str:
        data = json.loads(path.read_text())
        lookup = {seg.metadata["json_path"]: seg.text for seg in segments}
        self._apply_paths(data, "$", lookup)
        return json.dumps(data, indent=2, ensure_ascii=False)

    def _apply_paths(self, obj, base_path: str, lookup: dict[str, str]):
        if isinstance(obj, dict):
            for key in obj:
                child_path = f"{base_path}.{key}"
                if child_path in lookup:
                    obj[key] = lookup[child_path]
                else:
                    self._apply_paths(obj[key], child_path, lookup)
        elif isinstance(obj, list):
            for idx, item in enumerate(obj):
                child_path = f"{base_path}[{idx}]"
                if child_path in lookup:
                    obj[idx] = lookup[child_path]
                else:
                    self._apply_paths(item, child_path, lookup)
