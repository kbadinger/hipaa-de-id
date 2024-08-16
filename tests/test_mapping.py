"""Tests for mapping store."""

import tempfile
from pathlib import Path

from deid.mapping.store import MappingStore


def test_save_and_retrieve_mappings():
    with tempfile.NamedTemporaryFile(suffix=".db", delete=False) as f:
        db_path = Path(f.name)

    store = MappingStore(db_path)
    store.save_mappings("session-1", [
        {"original": "John Smith", "replacement": "Jane Doe", "entity_type": "PERSON", "score": 0.9},
        {"original": "123-45-6789", "replacement": "987-65-4321", "entity_type": "US_SSN", "score": 0.85},
    ])

    result = store.re_identify("Patient Jane Doe, SSN 987-65-4321")
    store.close()

    assert "John Smith" in result
    assert "123-45-6789" in result
    db_path.unlink()


def test_encrypted_mappings():
    with tempfile.NamedTemporaryFile(suffix=".db", delete=False) as f:
        db_path = Path(f.name)

    key = MappingStore.generate_key()
    store = MappingStore(db_path, encryption_key=key)
    store.save_mappings("session-1", [
        {"original": "John Smith", "replacement": "Jane Doe", "entity_type": "PERSON", "score": 0.9},
    ])
    store.close()

    # Without key — should NOT restore original
    store_no_key = MappingStore(db_path)
    result = store_no_key.re_identify("Patient Jane Doe")
    store_no_key.close()
    assert "John Smith" not in result

    # With key — should restore original
    store_with_key = MappingStore(db_path, encryption_key=key)
    result = store_with_key.re_identify("Patient Jane Doe")
    store_with_key.close()
    assert "John Smith" in result

    db_path.unlink()


def test_get_sessions():
    with tempfile.NamedTemporaryFile(suffix=".db", delete=False) as f:
        db_path = Path(f.name)

    store = MappingStore(db_path)
    store.save_mappings("session-1", [
        {"original": "A", "replacement": "B", "entity_type": "PERSON", "score": 0.9},
    ])
    store.save_mappings("session-2", [
        {"original": "C", "replacement": "D", "entity_type": "PERSON", "score": 0.9},
    ])

    sessions = store.get_sessions()
    store.close()

    assert len(sessions) == 2
    db_path.unlink()
