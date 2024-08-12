"""FHIR R4 parser — walks FHIR Bundle/Resource JSON and extracts PHI fields."""

from __future__ import annotations

import json
from pathlib import Path

from deid.parsers.base import BaseParser, TextSegment

# FHIR resource types and their PHI-containing paths
# These are the fields most likely to contain identifiable information
FHIR_PHI_PATHS = {
    "Patient": [
        "name.*.given.*", "name.*.family", "name.*.text", "name.*.prefix.*", "name.*.suffix.*",
        "telecom.*.value",
        "birthDate",
        "address.*.line.*", "address.*.city", "address.*.district",
        "address.*.postalCode", "address.*.text",
        "identifier.*.value",
        "photo.*.url", "photo.*.data",
        "contact.*.name.given.*", "contact.*.name.family", "contact.*.name.text",
        "contact.*.telecom.*.value",
        "contact.*.address.line.*", "contact.*.address.city",
        "contact.*.address.postalCode",
    ],
    "Practitioner": [
        "name.*.given.*", "name.*.family", "name.*.text",
        "telecom.*.value",
        "address.*.line.*", "address.*.city", "address.*.postalCode",
        "identifier.*.value",
        "birthDate",
    ],
    "RelatedPerson": [
        "name.*.given.*", "name.*.family", "name.*.text",
        "telecom.*.value",
        "address.*.line.*", "address.*.city", "address.*.postalCode",
        "birthDate",
    ],
    "Organization": [
        "telecom.*.value",
        "address.*.line.*", "address.*.city", "address.*.postalCode",
    ],
    "Location": [
        "telecom.*.value",
        "address.line.*", "address.city", "address.postalCode", "address.text",
    ],
}

# Fields that appear in any resource and may contain PHI in free text
NARRATIVE_FIELDS = ["text.div"]

# Resource types whose entire content should be scanned for PHI
FREE_TEXT_RESOURCES = [
    "DiagnosticReport",
    "DocumentReference",
    "ClinicalImpression",
    "Composition",
]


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

        # Extract known PHI fields
        phi_paths = FHIR_PHI_PATHS.get(resource_type, [])
        for field_path in phi_paths:
            self._extract_field(resource, field_path, base_path, segments)

        # Extract narrative text (present in most resources)
        for field_path in NARRATIVE_FIELDS:
            self._extract_field(resource, field_path, base_path, segments)

        # For free-text resources, also scan specific text fields
        if resource_type in FREE_TEXT_RESOURCES:
            for key in ["conclusion", "description", "text", "content"]:
                if key in resource and isinstance(resource[key], str) and resource[key].strip():
                    json_path = f"{base_path}.{key}"
                    segments.append(TextSegment(
                        text=resource[key],
                        source_key=json_path,
                        metadata={"json_path": json_path, "resource_type": resource_type},
                    ))

    def _extract_field(self, obj: dict | list, path: str, base_path: str, segments: list[TextSegment]):
        """Walk a dotted path with wildcard support (e.g., 'name.*.given.*')."""
        parts = path.split(".", 1)
        key = parts[0]
        remaining = parts[1] if len(parts) > 1 else None

        if key == "*":
            # Wildcard — iterate over list items or dict values
            if isinstance(obj, list):
                for idx, item in enumerate(obj):
                    child_path = f"{base_path}[{idx}]"
                    if remaining:
                        self._extract_field(item, remaining, child_path, segments)
                    elif isinstance(item, str) and item.strip():
                        segments.append(TextSegment(
                            text=item,
                            source_key=child_path,
                            metadata={"json_path": child_path},
                        ))
            return

        if not isinstance(obj, dict) or key not in obj:
            return

        value = obj[key]
        child_path = f"{base_path}.{key}"

        if remaining:
            if isinstance(value, list):
                for idx, item in enumerate(value):
                    self._extract_field(item, remaining, f"{child_path}[{idx}]", segments)
            elif isinstance(value, dict):
                self._extract_field(value, remaining, child_path, segments)
        else:
            # Leaf node
            if isinstance(value, str) and value.strip():
                segments.append(TextSegment(
                    text=value,
                    source_key=child_path,
                    metadata={"json_path": child_path},
                ))

    def reconstruct(self, path: Path, segments: list[TextSegment]) -> str:
        data = json.loads(path.read_text())
        lookup = {seg.metadata["json_path"]: seg.text for seg in segments}

        self._apply_paths(data, "$", lookup)
        return json.dumps(data, indent=2, ensure_ascii=False)

    def _apply_paths(self, obj, base_path: str, lookup: dict[str, str]):
        """Recursively apply transformed values back into the FHIR structure."""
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
