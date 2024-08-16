"""Tests for transformation engine."""

from deid.detector.engine import PhiEntity
from deid.transformer.engine import Transformer


def _make_entity(entity_type, text, start, end, score=0.9):
    return PhiEntity(entity_type=entity_type, text=text, start=start, end=end, score=score)


def test_pseudonymize_replaces_name():
    t = Transformer(mode="pseudonymize", seed=42)
    text = "Patient: John Smith"
    entities = [_make_entity("PERSON", "John Smith", 9, 19)]
    result, mappings = t.transform(text, entities)
    assert "John Smith" not in result
    assert len(mappings) == 1
    assert mappings[0]["original"] == "John Smith"


def test_pseudonymize_consistent():
    """Same input should produce same output."""
    t = Transformer(mode="pseudonymize", seed=42)
    text = "John Smith and John Smith"
    entities = [
        _make_entity("PERSON", "John Smith", 0, 10),
        _make_entity("PERSON", "John Smith", 15, 25),
    ]
    result, mappings = t.transform(text, entities)
    # Both replacements should be the same fake name
    assert mappings[0]["replacement"] == mappings[1]["replacement"]


def test_redact_mode():
    t = Transformer(mode="redact")
    text = "Patient: John Smith"
    entities = [_make_entity("PERSON", "John Smith", 9, 19)]
    result, mappings = t.transform(text, entities)
    assert "[REDACTED-PERSON-1]" in result


def test_redact_consistent():
    t = Transformer(mode="redact")
    text = "John Smith and John Smith"
    entities = [
        _make_entity("PERSON", "John Smith", 0, 10),
        _make_entity("PERSON", "John Smith", 15, 25),
    ]
    result, mappings = t.transform(text, entities)
    assert mappings[0]["replacement"] == mappings[1]["replacement"]


def test_transform_value_direct():
    t = Transformer(mode="pseudonymize", seed=42)
    result = t.transform_value("PERSON", "John Smith")
    assert result != "John Smith"
    assert len(result) > 0


def test_multiple_entity_types():
    t = Transformer(mode="pseudonymize", seed=42)
    text = "John Smith, SSN 123-45-6789, DOB 03/15/1978"
    entities = [
        _make_entity("PERSON", "John Smith", 0, 10),
        _make_entity("US_SSN", "123-45-6789", 16, 27),
        _make_entity("DATE_TIME", "03/15/1978", 33, 43),
    ]
    result, mappings = t.transform(text, entities)
    assert "John Smith" not in result
    assert "123-45-6789" not in result
    assert "03/15/1978" not in result
    assert len(mappings) == 3
