"""HL7v2 parser — extracts PHI from known HL7 segment fields."""

from __future__ import annotations

from pathlib import Path

import hl7

from deid.parsers.base import BaseParser, TextSegment

# HL7v2 segments and field positions (1-indexed) known to contain PHI
# Reference: HL7 v2.x specification
HL7_PHI_FIELDS = {
    "PID": {
        3: "patient_id",           # Patient Identifier List
        5: "patient_name",         # Patient Name
        7: "date_of_birth",        # Date/Time of Birth
        8: "sex",                  # (not PHI but often alongside)
        11: "patient_address",     # Patient Address
        13: "phone_home",         # Phone Number - Home
        14: "phone_business",     # Phone Number - Business
        19: "ssn",                # SSN
    },
    "NK1": {
        2: "next_of_kin_name",    # Name
        4: "nok_address",         # Address
        5: "nok_phone",           # Phone Number
        6: "nok_phone_business",  # Business Phone
    },
    "IN1": {
        2: "insurance_plan_id",   # Insurance Plan ID
        3: "insurance_company_id", # Insurance Company ID
        16: "insured_name",       # Name of Insured
        19: "insured_address",    # Insured's Address
    },
    "GT1": {
        3: "guarantor_name",      # Guarantor Name
        5: "guarantor_address",   # Guarantor Address
        6: "guarantor_phone_home", # Guarantor Ph Num - Home
        7: "guarantor_phone_biz",  # Guarantor Ph Num - Business
    },
    "PV1": {
        7: "attending_doctor",    # Attending Doctor
        8: "referring_doctor",    # Referring Doctor
        9: "consulting_doctor",   # Consulting Doctor
    },
    "OBX": {
        5: "observation_value",   # Observation Value (may contain free text)
    },
    "NTE": {
        3: "comment",             # Comment (free text)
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

            for field_idx, field_label in phi_fields.items():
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
                    segment[field_idx] = ["^".join(components)]

        return str(message)
