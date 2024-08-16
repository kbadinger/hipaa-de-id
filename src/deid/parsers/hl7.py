"""HL7v2 parser — extracts PHI from known HL7 segment fields."""

from __future__ import annotations

from pathlib import Path

import hl7

from deid.parsers.base import BaseParser, TextSegment

# HL7v2 segments and field positions (1-indexed) known to contain PHI
# Each entry: field_index -> (label, phi_entity_type_or_None)
# None means "run NER detection" (for free text fields)
HL7_PHI_FIELDS = {
    "PID": {
        3: ("patient_id", None),
        5: ("patient_name", "PERSON"),
        7: ("date_of_birth", "DATE_TIME"),
        11: ("patient_address", "LOCATION"),
        13: ("phone_home", "PHONE_NUMBER"),
        14: ("phone_business", "PHONE_NUMBER"),
        19: ("ssn", "US_SSN"),
    },
    "NK1": {
        2: ("next_of_kin_name", "PERSON"),
        4: ("nok_address", "LOCATION"),
        5: ("nok_phone", "PHONE_NUMBER"),
        6: ("nok_phone_business", "PHONE_NUMBER"),
    },
    "IN1": {
        2: ("insurance_plan_id", "HEALTH_PLAN_ID"),
        3: ("insurance_company_id", "HEALTH_PLAN_ID"),
        16: ("insured_name", "PERSON"),
        19: ("insured_address", "LOCATION"),
    },
    "GT1": {
        3: ("guarantor_name", "PERSON"),
        5: ("guarantor_address", "LOCATION"),
        6: ("guarantor_phone_home", "PHONE_NUMBER"),
        7: ("guarantor_phone_biz", "PHONE_NUMBER"),
    },
    "PV1": {
        7: ("attending_doctor", "PERSON"),
        8: ("referring_doctor", "PERSON"),
        9: ("consulting_doctor", "PERSON"),
    },
    "OBX": {
        5: ("observation_value", None),   # free text — NER scan
    },
    "NTE": {
        3: ("comment", None),             # free text — NER scan
    },
}


class Hl7Parser(BaseParser):
    """Parses HL7v2 pipe-delimited messages and extracts PHI fields."""

    def parse(self, path: Path) -> list[TextSegment]:
        raw = path.read_text()
        segments = []

        # HL7 messages use \r as segment separator; normalize
        raw = raw.replace("\r\n", "\r").replace("\n", "\r")
        message = hl7.parse(raw)

        for seg_idx, segment in enumerate(message):
            seg_id = str(segment[0][0]) if len(segment) > 0 else ""

            if seg_id not in HL7_PHI_FIELDS:
                continue

            phi_fields = HL7_PHI_FIELDS[seg_id]

            for field_idx, (field_label, phi_type) in phi_fields.items():
                if field_idx >= len(segment):
                    continue

                field_value = str(segment[field_idx])
                if not field_value.strip():
                    continue

                # HL7 fields use ^ as component separator — extract all components
                components = field_value.split("^")
                for comp_idx, comp in enumerate(components):
                    if comp.strip():
                        source_key = f"seg:{seg_idx}:{seg_id}.{field_idx}.{comp_idx}"
                        segments.append(TextSegment(
                            text=comp.strip(),
                            source_key=source_key,
                            metadata={
                                "segment_index": seg_idx,
                                "segment_id": seg_id,
                                "field_index": field_idx,
                                "component_index": comp_idx,
                                "field_label": field_label,
                            },
                            known_phi_type=phi_type,
                        ))

        return segments

    def reconstruct(self, path: Path, segments: list[TextSegment]) -> str:
        raw = path.read_text()
        raw = raw.replace("\r\n", "\r").replace("\n", "\r")
        message = hl7.parse(raw)

        # Build lookup: (seg_idx, field_idx, comp_idx) -> transformed text
        lookup = {}
        for seg in segments:
            key = (
                seg.metadata["segment_index"],
                seg.metadata["field_index"],
                seg.metadata["component_index"],
            )
            lookup[key] = seg.text

        # Apply transformations back into the parsed message
        for seg_idx, segment in enumerate(message):
            seg_id = str(segment[0][0]) if len(segment) > 0 else ""
            if seg_id not in HL7_PHI_FIELDS:
                continue

            for field_idx in HL7_PHI_FIELDS[seg_id]:
                if field_idx >= len(segment):
                    continue

                field_value = str(segment[field_idx])
                components = field_value.split("^")
                modified = False

                for comp_idx in range(len(components)):
                    key = (seg_idx, field_idx, comp_idx)
                    if key in lookup:
                        components[comp_idx] = lookup[key]
                        modified = True

                if modified:
                    # Rebuild using hl7 containers for proper formatting
                    repetition = hl7.Repetition("^", components)
                    segment[field_idx] = hl7.Field("~", [repetition])

        return str(message)
