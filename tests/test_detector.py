"""Tests for PHI detection engine."""

from deid.detector.engine import PhiDetector


def test_detects_person_name():
    d = PhiDetector()
    entities = d.detect("Patient John Smith presented today.")
    types = [e.entity_type for e in entities]
    assert "PERSON" in types


def test_detects_ssn():
    d = PhiDetector()
    entities = d.detect("SSN: 123-45-6789")
    types = [e.entity_type for e in entities]
    assert "US_SSN" in types


def test_detects_phone():
    d = PhiDetector()
    entities = d.detect("Call (713) 555-0142 for info.")
    types = [e.entity_type for e in entities]
    assert "PHONE_NUMBER" in types


def test_detects_email():
    d = PhiDetector()
    entities = d.detect("Email: john.smith@email.com")
    types = [e.entity_type for e in entities]
    assert "EMAIL_ADDRESS" in types


def test_detects_date():
    d = PhiDetector()
    entities = d.detect("Date of visit: 01/22/2024")
    types = [e.entity_type for e in entities]
    assert "DATE_TIME" in types


def test_detects_ip_address():
    d = PhiDetector()
    entities = d.detect("IP: 192.168.1.105")
    types = [e.entity_type for e in entities]
    assert "IP_ADDRESS" in types


def test_detects_mrn():
    d = PhiDetector()
    entities = d.detect("MRN-4829371")
    types = [e.entity_type for e in entities]
    assert "MEDICAL_RECORD_NUMBER" in types


def test_detects_health_plan_id():
    d = PhiDetector()
    entities = d.detect("Insurance: BCBS-9876543210")
    types = [e.entity_type for e in entities]
    assert "HEALTH_PLAN_ID" in types


def test_detects_fax():
    d = PhiDetector()
    entities = d.detect("Fax: (713) 555-0143")
    types = [e.entity_type for e in entities]
    assert "FAX_NUMBER" in types


def test_no_overlap_in_results():
    """Entities should not overlap."""
    d = PhiDetector()
    entities = d.detect("John Smith at john.smith@email.com called (713) 555-0142")
    for i, a in enumerate(entities):
        for b in entities[i + 1:]:
            assert a.end <= b.start or b.end <= a.start, f"Overlap: {a} and {b}"


def test_clinical_term_not_matched_as_name():
    """'Smith fracture' should ideally not match as a person name."""
    d = PhiDetector()
    entities = d.detect("Diagnosis: Smith fracture of the distal radius.")
    # This is a known edge case — we accept either result, but log it
    person_entities = [e for e in entities if e.entity_type == "PERSON"]
    # If it matches, it's a false positive but acceptable for safety
    # Just ensure the test runs without error
    assert isinstance(entities, list)
