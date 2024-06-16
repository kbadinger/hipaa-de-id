"""Custom Presidio recognizers for healthcare-specific PHI patterns."""

from __future__ import annotations

from presidio_analyzer import Pattern, PatternRecognizer


class MrnRecognizer(PatternRecognizer):
    """Recognizes Medical Record Numbers (MRN-NNNNNNN pattern)."""

    def __init__(self):
        patterns = [
            Pattern("mrn_prefix", r"\bMRN[-:]?\s*\d{5,10}\b", 0.9),
            Pattern("mrn_hash", r"\b\d{7,10}\b", 0.3),  # low confidence standalone
        ]
        super().__init__(
            supported_entity="MEDICAL_RECORD_NUMBER",
            patterns=patterns,
            supported_language="en",
        )


class HealthPlanIdRecognizer(PatternRecognizer):
    """Recognizes health plan beneficiary IDs."""

    def __init__(self):
        patterns = [
            Pattern("hpb_prefix", r"\bHPB[-:]?\s*\d{4}[-]?\d{4,8}\b", 0.9),
            Pattern("bcbs_id", r"\bBCBS[-:]?\s*\d{7,12}\b", 0.9),
            Pattern("insurance_id", r"\b[A-Z]{2,6}[-:]?\s*\d{7,12}\b", 0.5),
        ]
        super().__init__(
            supported_entity="HEALTH_PLAN_ID",
            patterns=patterns,
            supported_language="en",
        )


class DeviceSerialRecognizer(PatternRecognizer):
    """Recognizes medical device serial numbers."""

    def __init__(self):
        patterns = [
            Pattern("sn_prefix", r"\bSN[-:]?\s*[A-Z0-9]{2,5}[-]\d{4}[-]\d{3,8}\b", 0.9),
            Pattern("serial_label", r"(?i)device\s*(?:serial|number|no|#)\s*[:.]?\s*[A-Z0-9-]{6,20}", 0.7),
        ]
        super().__init__(
            supported_entity="DEVICE_SERIAL",
            patterns=patterns,
            supported_language="en",
        )


class DriversLicenseRecognizer(PatternRecognizer):
    """Recognizes US driver's license numbers."""

    def __init__(self):
        patterns = [
            Pattern("dl_prefix", r"\b[A-Z]{2}[-]?DL[-]?\d{6,10}\b", 0.9),
            Pattern("dl_label", r"(?i)(?:driver'?s?\s*license|DL)\s*(?:number|no|#)?[:.]?\s*[A-Z0-9-]{6,15}", 0.8),
        ]
        super().__init__(
            supported_entity="DRIVERS_LICENSE",
            patterns=patterns,
            supported_language="en",
        )


class AccountNumberRecognizer(PatternRecognizer):
    """Recognizes account numbers."""

    def __init__(self):
        patterns = [
            Pattern("acct_label", r"(?i)(?:account)\s*(?:number|no|#)?[:.]?\s*\d{6,15}", 0.85),
        ]
        super().__init__(
            supported_entity="ACCOUNT_NUMBER",
            patterns=patterns,
            supported_language="en",
        )


class FaxRecognizer(PatternRecognizer):
    """Recognizes fax numbers (often labeled)."""

    def __init__(self):
        patterns = [
            Pattern("fax_label", r"(?i)fax\s*[:.]?\s*\(?\d{3}\)?[-.\s]?\d{3}[-.\s]?\d{4}", 0.9),
        ]
        super().__init__(
            supported_entity="FAX_NUMBER",
            patterns=patterns,
            supported_language="en",
        )


class SsnPatternRecognizer(PatternRecognizer):
    """Pattern-based SSN recognizer that catches any NNN-NN-NNNN format.

    Presidio's built-in US_SSN validates against real SSN rules, which misses
    test/fake SSNs. For HIPAA de-id we must catch anything that LOOKS like an SSN.
    """

    def __init__(self):
        patterns = [
            Pattern("ssn_dashed", r"\b\d{3}-\d{2}-\d{4}\b", 0.85),
            Pattern("ssn_spaced", r"\b\d{3}\s\d{2}\s\d{4}\b", 0.85),
            Pattern("ssn_plain", r"(?i)(?:ssn|social)\s*[:.]?\s*\d{9}\b", 0.9),
        ]
        super().__init__(
            supported_entity="US_SSN",
            patterns=patterns,
            supported_language="en",
        )


class ZipCodeRecognizer(PatternRecognizer):
    """Recognizes US ZIP codes (5-digit and ZIP+4)."""

    def __init__(self):
        patterns = [
            Pattern("zip5", r"(?<=[A-Z]{2}\s)\d{5}(?:-\d{4})?\b", 0.7),
        ]
        super().__init__(
            supported_entity="ZIP_CODE",
            patterns=patterns,
            supported_language="en",
        )


ALL_CUSTOM_RECOGNIZERS = [
    MrnRecognizer,
    HealthPlanIdRecognizer,
    DeviceSerialRecognizer,
    DriversLicenseRecognizer,
    AccountNumberRecognizer,
    FaxRecognizer,
    SsnPatternRecognizer,
    ZipCodeRecognizer,
]
