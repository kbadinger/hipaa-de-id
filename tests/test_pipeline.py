"""Integration tests for the full pipeline."""

import tempfile
from pathlib import Path

FIXTURES = Path(__file__).parent / "fixtures"


def test_text_pipeline_end_to_end():
    """Process a clinical note and verify PHI is removed."""
    from deid.pipeline import run_pipeline

    with tempfile.TemporaryDirectory() as tmpdir:
        output = Path(tmpdir) / "output.txt"
        mapping = Path(tmpdir) / "mappings.db"

        result = run_pipeline(
            input_path=FIXTURES / "sample_note.txt",
            output_path=output,
            mapping_path=mapping,
            mode="pseudonymize",
            seed=42,
        )

        assert result["entities_found"] > 20
        assert output.exists()
        assert mapping.exists()

        output_text = output.read_text()
        assert "John Michael Smith" not in output_text
        assert "123-45-6789" not in output_text


def test_redact_pipeline():
    from deid.pipeline import run_pipeline

    with tempfile.TemporaryDirectory() as tmpdir:
        output = Path(tmpdir) / "output.txt"
        mapping = Path(tmpdir) / "mappings.db"

        result = run_pipeline(
            input_path=FIXTURES / "sample_note.txt",
            output_path=output,
            mapping_path=mapping,
            mode="redact",
        )

        output_text = output.read_text()
        assert "[REDACTED-PERSON-" in output_text
        assert "John Michael Smith" not in output_text


def test_csv_pipeline():
    from deid.pipeline import run_pipeline

    with tempfile.TemporaryDirectory() as tmpdir:
        output = Path(tmpdir) / "output.csv"
        mapping = Path(tmpdir) / "mappings.db"

        result = run_pipeline(
            input_path=FIXTURES / "sample_patients.csv",
            output_path=output,
            mapping_path=mapping,
            mode="pseudonymize",
            seed=42,
        )

        assert result["entities_found"] > 10
        output_text = output.read_text()
        assert "John" not in output_text or "Smith" not in output_text


def test_json_pipeline():
    from deid.pipeline import run_pipeline

    with tempfile.TemporaryDirectory() as tmpdir:
        output = Path(tmpdir) / "output.json"
        mapping = Path(tmpdir) / "mappings.db"

        result = run_pipeline(
            input_path=FIXTURES / "sample_patient.json",
            output_path=output,
            mapping_path=mapping,
            mode="pseudonymize",
            seed=42,
        )

        assert result["entities_found"] > 5
        import json
        data = json.loads(output.read_text())
        assert data["patient"]["first_name"] != "John"


def test_fhir_pipeline():
    from deid.pipeline import run_pipeline

    with tempfile.TemporaryDirectory() as tmpdir:
        output = Path(tmpdir) / "output.json"
        mapping = Path(tmpdir) / "mappings.db"

        result = run_pipeline(
            input_path=FIXTURES / "sample_patient.fhir.json",
            output_path=output,
            mapping_path=mapping,
            format_hint="fhir",
            mode="pseudonymize",
            seed=42,
        )

        assert result["entities_found"] > 15
        import json
        data = json.loads(output.read_text())
        assert data["resourceType"] == "Bundle"


def test_hl7_pipeline():
    from deid.pipeline import run_pipeline

    with tempfile.TemporaryDirectory() as tmpdir:
        output = Path(tmpdir) / "output.hl7"
        mapping = Path(tmpdir) / "mappings.db"

        result = run_pipeline(
            input_path=FIXTURES / "sample_message.hl7",
            output_path=output,
            mapping_path=mapping,
            format_hint="hl7",
            mode="pseudonymize",
            seed=42,
        )

        assert result["entities_found"] > 20
        output_text = output.read_text()
        assert "MSH|" in output_text


def test_round_trip_re_identification():
    """De-identify then re-identify — original values should be restored."""
    from deid.mapping.store import MappingStore
    from deid.pipeline import run_pipeline

    with tempfile.TemporaryDirectory() as tmpdir:
        output = Path(tmpdir) / "output.txt"
        mapping = Path(tmpdir) / "mappings.db"

        result = run_pipeline(
            input_path=FIXTURES / "sample_note.txt",
            output_path=output,
            mapping_path=mapping,
            mode="pseudonymize",
            seed=42,
        )

        store = MappingStore(mapping)
        deid_text = output.read_text()
        reid_text = store.re_identify(deid_text)
        store.close()

        # Key identifiers should be restored
        assert "John Michael Smith" in reid_text
        assert "01/22/2024" in reid_text


def test_audit_log_created():
    from deid.audit.logger import AuditLog
    from deid.pipeline import run_pipeline

    with tempfile.TemporaryDirectory() as tmpdir:
        output = Path(tmpdir) / "output.txt"
        mapping = Path(tmpdir) / "mappings.db"

        run_pipeline(
            input_path=FIXTURES / "sample_note.txt",
            output_path=output,
            mapping_path=mapping,
        )

        audit = AuditLog(Path(tmpdir) / "audit.db")
        entries = audit.get_entries()
        audit.close()

        assert len(entries) == 1
        assert entries[0]["operation"] == "de-identify"
        assert entries[0]["entities_found"] > 0
