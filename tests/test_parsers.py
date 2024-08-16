"""Tests for format parsers."""

from pathlib import Path

import pytest

FIXTURES = Path(__file__).parent / "fixtures"


class TestTextParser:
    def test_parse_returns_single_segment(self):
        from deid.parsers.text import TextParser
        p = TextParser()
        segments = p.parse(FIXTURES / "sample_note.txt")
        assert len(segments) == 1
        assert "John Michael Smith" in segments[0].text

    def test_reconstruct_preserves_text(self):
        from deid.parsers.text import TextParser
        p = TextParser()
        segments = p.parse(FIXTURES / "sample_note.txt")
        result = p.reconstruct(FIXTURES / "sample_note.txt", segments)
        assert result == (FIXTURES / "sample_note.txt").read_text()


class TestCsvParser:
    def test_parse_detects_phi_columns(self):
        from deid.parsers.csv_parser import CsvParser
        p = CsvParser()
        segments = p.parse(FIXTURES / "sample_patients.csv")
        columns = {s.metadata["column"] for s in segments}
        assert "first_name" in columns
        assert "last_name" in columns
        assert "ssn" in columns
        assert "phone" in columns

    def test_parse_skips_non_phi_columns(self):
        from deid.parsers.csv_parser import CsvParser
        p = CsvParser()
        segments = p.parse(FIXTURES / "sample_patients.csv")
        columns = {s.metadata["column"] for s in segments}
        assert "diagnosis" not in columns

    def test_reconstruct_preserves_structure(self):
        from deid.parsers.csv_parser import CsvParser
        p = CsvParser()
        segments = p.parse(FIXTURES / "sample_patients.csv")
        result = p.reconstruct(FIXTURES / "sample_patients.csv", segments)
        lines = result.strip().split("\n")
        assert len(lines) == 4  # header + 3 data rows


class TestJsonParser:
    def test_parse_extracts_phi_keys(self):
        from deid.parsers.json_parser import JsonParser
        p = JsonParser()
        segments = p.parse(FIXTURES / "sample_patient.json")
        keys = {s.metadata["json_path"] for s in segments}
        assert "$.patient.first_name" in keys
        assert "$.patient.ssn" in keys
        assert "$.patient.notes" in keys

    def test_reconstruct_valid_json(self):
        import json
        from deid.parsers.json_parser import JsonParser
        p = JsonParser()
        segments = p.parse(FIXTURES / "sample_patient.json")
        result = p.reconstruct(FIXTURES / "sample_patient.json", segments)
        data = json.loads(result)
        assert "patient" in data


class TestFhirParser:
    def test_parse_extracts_patient_fields(self):
        from deid.parsers.fhir import FhirParser
        p = FhirParser()
        segments = p.parse(FIXTURES / "sample_patient.fhir.json")
        phi_types = {s.known_phi_type for s in segments if s.known_phi_type}
        assert "PERSON" in phi_types
        assert "DATE_TIME" in phi_types
        assert "LOCATION" in phi_types

    def test_parse_extracts_free_text(self):
        from deid.parsers.fhir import FhirParser
        p = FhirParser()
        segments = p.parse(FIXTURES / "sample_patient.fhir.json")
        auto_segments = [s for s in segments if s.known_phi_type is None]
        # Should include DiagnosticReport conclusion and telecom values
        assert len(auto_segments) > 0

    def test_reconstruct_valid_json(self):
        import json
        from deid.parsers.fhir import FhirParser
        p = FhirParser()
        segments = p.parse(FIXTURES / "sample_patient.fhir.json")
        result = p.reconstruct(FIXTURES / "sample_patient.fhir.json", segments)
        data = json.loads(result)
        assert data["resourceType"] == "Bundle"


class TestHl7Parser:
    def test_parse_extracts_pid_fields(self):
        from deid.parsers.hl7 import Hl7Parser
        p = Hl7Parser()
        segments = p.parse(FIXTURES / "sample_message.hl7")
        labels = {s.metadata["field_label"] for s in segments}
        assert "patient_name" in labels

    def test_parse_extracts_free_text(self):
        from deid.parsers.hl7 import Hl7Parser
        p = Hl7Parser()
        segments = p.parse(FIXTURES / "sample_message.hl7")
        auto_segments = [s for s in segments if s.known_phi_type is None]
        # OBX and NTE fields should be auto-detected
        assert len(auto_segments) > 0

    def test_reconstruct_preserves_segments(self):
        from deid.parsers.hl7 import Hl7Parser
        p = Hl7Parser()
        segments = p.parse(FIXTURES / "sample_message.hl7")
        result = p.reconstruct(FIXTURES / "sample_message.hl7", segments)
        assert "MSH|" in result
        assert "PID|" in result
