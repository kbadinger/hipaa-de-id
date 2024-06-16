"""Per-PHI-type transformation strategies."""

from __future__ import annotations

import random
import re
from datetime import datetime, timedelta

from faker import Faker


class TransformStrategy:
    """Generates consistent fake replacements for PHI."""

    def __init__(self, seed: int | None = None, date_shift_days: int = 0):
        self._faker = Faker()
        if seed is not None:
            Faker.seed(seed)
            random.seed(seed)

        # Random date shift if not specified
        self._date_shift = timedelta(
            days=date_shift_days if date_shift_days != 0 else random.randint(-365, -30)
        )

        # Cache for consistent replacements: original -> fake
        self._cache: dict[str, str] = {}

    def transform(self, entity_type: str, original: str) -> str:
        """Return a consistent fake replacement for the given PHI."""
        cache_key = f"{entity_type}:{original.lower().strip()}"
        if cache_key in self._cache:
            return self._cache[cache_key]

        replacement = self._generate(entity_type, original)
        self._cache[cache_key] = replacement
        return replacement

    def _generate(self, entity_type: str, original: str) -> str:
        generators = {
            "PERSON": self._fake_name,
            "LOCATION": self._fake_address,
            "DATE_TIME": self._shift_date,
            "PHONE_NUMBER": self._fake_phone,
            "FAX_NUMBER": self._fake_phone,
            "EMAIL_ADDRESS": self._fake_email,
            "US_SSN": self._fake_ssn,
            "US_BANK_NUMBER": self._fake_account,
            "US_DRIVER_LICENSE": self._fake_license,
            "DRIVERS_LICENSE": self._fake_license,
            "MEDICAL_LICENSE": self._fake_mrn,
            "MEDICAL_RECORD_NUMBER": self._fake_mrn,
            "HEALTH_PLAN_ID": lambda _: f"HPL-{random.randint(1000000, 9999999)}",
            "ACCOUNT_NUMBER": self._fake_account,
            "DEVICE_SERIAL": lambda _: f"SN-DEV-{random.randint(1000, 9999)}-{random.randint(10000, 99999)}",
            "IP_ADDRESS": self._fake_ip,
            "URL": lambda _: "[REDACTED-URL]",
            "ZIP_CODE": lambda _: f"{random.randint(10000, 99999)}",
        }
        generator = generators.get(entity_type, lambda _: f"[REDACTED-{entity_type}]")
        return generator(original)

    def _fake_name(self, _original: str) -> str:
        return self._faker.name()

    def _fake_address(self, _original: str) -> str:
        return self._faker.city() + ", " + self._faker.state_abbr()

    def _shift_date(self, original: str) -> str:
        for fmt in ("%m/%d/%Y", "%Y-%m-%d", "%m-%d-%Y", "%B %d, %Y", "%b %d, %Y", "%m/%d/%y"):
            try:
                dt = datetime.strptime(original.strip(), fmt)
                shifted = dt + self._date_shift
                return shifted.strftime(fmt)
            except ValueError:
                continue
        # If we can't parse it, redact
        return "[REDACTED-DATE]"

    def _fake_phone(self, _original: str) -> str:
        return self._faker.phone_number()

    def _fake_email(self, _original: str) -> str:
        return self._faker.email()

    def _fake_ssn(self, _original: str) -> str:
        return self._faker.ssn()

    def _fake_account(self, _original: str) -> str:
        return self._faker.bban()

    def _fake_license(self, _original: str) -> str:
        return f"DL-{random.randint(100000, 999999)}"

    def _fake_mrn(self, _original: str) -> str:
        return f"MRN-{random.randint(1000000, 9999999)}"

    def _fake_ip(self, _original: str) -> str:
        return self._faker.ipv4()


class RedactStrategy:
    """Replaces PHI with [REDACTED-TYPE-N] tokens."""

    def __init__(self):
        self._counters: dict[str, int] = {}
        self._cache: dict[str, str] = {}

    def transform(self, entity_type: str, original: str) -> str:
        cache_key = f"{entity_type}:{original.lower().strip()}"
        if cache_key in self._cache:
            return self._cache[cache_key]

        count = self._counters.get(entity_type, 0) + 1
        self._counters[entity_type] = count
        replacement = f"[REDACTED-{entity_type}-{count}]"
        self._cache[cache_key] = replacement
        return replacement
