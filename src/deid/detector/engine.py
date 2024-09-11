"""PHI detection engine wrapping Microsoft Presidio."""

from __future__ import annotations

from dataclasses import dataclass

from presidio_analyzer import AnalyzerEngine, Pattern, PatternRecognizer, RecognizerResult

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

    def __init__(self, language: str = "en", score_threshold: float = 0.35, custom_patterns: list[dict] | None = None):
        self.language = language
        self.score_threshold = score_threshold
        self._analyzer = AnalyzerEngine()

        # Register custom recognizers
        for recognizer_cls in ALL_CUSTOM_RECOGNIZERS:
            self._analyzer.registry.add_recognizer(recognizer_cls())

        # Register config-driven custom patterns
        if custom_patterns:
            self._register_custom_patterns(custom_patterns)

    def _register_custom_patterns(self, patterns: list[dict]):
        """Register custom regex patterns from config."""
        for p in patterns:
            entity_type = p["entity_type"]
            recognizer = PatternRecognizer(
                supported_entity=entity_type,
                patterns=[Pattern(p["name"], p["regex"], p.get("score", 0.8))],
                supported_language=self.language,
            )
            self._analyzer.registry.add_recognizer(recognizer)
            # Add entity type to detection list if new
            if entity_type not in PRESIDIO_ENTITIES:
                PRESIDIO_ENTITIES.append(entity_type)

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

        return self._resolve_overlaps(entities)

    @staticmethod
    def _resolve_overlaps(entities: list[PhiEntity]) -> list[PhiEntity]:
        """Remove overlapping entities, keeping the highest-scoring one."""
        if not entities:
            return []

        # Sort by score descending so we keep highest-scoring entities
        by_score = sorted(entities, key=lambda e: e.score, reverse=True)
        kept: list[PhiEntity] = []

        for entity in by_score:
            # Check if this entity overlaps with any already-kept entity
            overlaps = False
            for k in kept:
                if entity.start < k.end and entity.end > k.start:
                    overlaps = True
                    break
            if not overlaps:
                kept.append(entity)

        # Sort by position for output
        kept.sort(key=lambda e: e.start)
        return kept
