"""CSV parser with column-aware PHI detection."""

from __future__ import annotations

import csv
import io
from pathlib import Path

from deid.parsers.base import BaseParser, TextSegment

# Column names that are likely PHI (case-insensitive substring match)
PHI_COLUMN_HINTS = [
    "name", "first_name", "last_name", "patient", "dob", "date_of_birth",
    "birth", "ssn", "social", "mrn", "medical_record", "phone", "fax",
    "email", "address", "street", "city", "zip", "postal", "state",
    "license", "account", "insurance", "beneficiary", "ip_address",
    "contact", "emergency", "provider", "physician", "doctor", "nurse",
]


def _is_phi_column(header: str) -> bool:
    """Check if a column header suggests PHI content."""
    normalized = header.lower().replace(" ", "_").replace("-", "_")
    return any(hint in normalized for hint in PHI_COLUMN_HINTS)


class CsvParser(BaseParser):
    """Parses CSV files, extracting each cell as a text segment."""

    def __init__(self, phi_columns: list[str] | None = None, scan_all: bool = False):
        self._forced_phi_columns = phi_columns or []
        self._scan_all = scan_all

    def parse(self, path: Path) -> list[TextSegment]:
        segments = []
        text = path.read_text()
        reader = csv.DictReader(io.StringIO(text))

        if not reader.fieldnames:
            return segments

        # Determine which columns to scan
        columns_to_scan = set()
        for col in reader.fieldnames:
            if self._scan_all or _is_phi_column(col) or col in self._forced_phi_columns:
                columns_to_scan.add(col)

        for row_idx, row in enumerate(reader):
            for col in columns_to_scan:
                value = row.get(col, "")
                if value and value.strip():
                    segments.append(TextSegment(
                        text=value,
                        source_key=f"row:{row_idx}:col:{col}",
                        metadata={"row": row_idx, "column": col},
                    ))

        return segments

    def reconstruct(self, path: Path, segments: list[TextSegment]) -> str:
        text = path.read_text()
        reader = csv.DictReader(io.StringIO(text))

        if not reader.fieldnames:
            return text

        # Build lookup: (row, col) -> transformed text
        lookup = {}
        for seg in segments:
            row = seg.metadata["row"]
            col = seg.metadata["column"]
            lookup[(row, col)] = seg.text

        output = io.StringIO()
        writer = csv.DictWriter(output, fieldnames=reader.fieldnames)
        writer.writeheader()

        for row_idx, row in enumerate(reader):
            for col in reader.fieldnames:
                if (row_idx, col) in lookup:
                    row[col] = lookup[(row_idx, col)]
            writer.writerow(row)

        return output.getvalue()
