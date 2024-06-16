"""PHI detection engine wrapping Microsoft Presidio."""

from __future__ import annotations

from dataclasses import dataclass

from presidio_analyzer import AnalyzerEngine, RecognizerResult

from deid.detector.recognizers.healthcare import ALL_CUSTOM_RECOGNIZERS

# All entity types we want to detect (built-in + custom)
PRESIDIO_ENTITIES = [
    # Built-in Presidio entities
    "PERSON",
    "LOCATION",
    "DATE_TIME",
    "PHONE_NUMBER",
    "EMAIL_ADDRESS",
    "US_SSN",
    "US_DRIVER_LICENSE",
    "US_BANK_NUMBER",
    "IP_ADDRESS",
    "URL",
    "MEDICAL_LICENSE",
    # Custom healthcare entities
    "MEDICAL_RECORD_NUMBER",
    "HEALTH_PLAN_ID",
    "DEVICE_SERIAL",
    "DRIVERS_LICENSE",
    "ACCOUNT_NUMBER",
    "FAX_NUMBER",
    "ZIP_CODE",
]


@dataclass
class PhiEntity:
    """A detected PHI entity."""

    entity_type: str
    text: str
    start: int
    end: int
    score: float


class PhiDetector:
    """Detects PHI in text using Presidio with custom healthcare recognizers."""

    def __init__(self, language: str = "en", score_threshold: float = 0.35):
        self.language = language
        self.score_threshold = score_threshold
        self._analyzer = AnalyzerEngine()

        # Register custom recognizers
        for recognizer_cls in ALL_CUSTOM_RECOGNIZERS:
            self._analyzer.registry.add_recognizer(recognizer_cls())

    def detect(self, text: str) -> list[PhiEntity]:
        """Detect all PHI entities in text."""
        results: list[RecognizerResult] = self._analyzer.analyze(
            text=text,
            language=self.language,
            score_threshold=self.score_threshold,
            entities=PRESIDIO_ENTITIES,
        )

        entities = []
        for r in results:
            entities.append(
                PhiEntity(
                    entity_type=r.entity_type,
                    text=text[r.start:r.end],
                    start=r.start,
                    end=r.end,
                    score=r.score,
                )
            )

        # Sort by position
        entities.sort(key=lambda e: e.start)
        return entities
