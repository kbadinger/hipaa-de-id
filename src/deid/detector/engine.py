"""PHI detection engine wrapping Microsoft Presidio."""

from dataclasses import dataclass

from presidio_analyzer import AnalyzerEngine, RecognizerResult

# Map HIPAA Safe Harbor identifiers to Presidio entity types
SAFE_HARBOR_ENTITIES = [
    "PERSON",           # 1. Names
    "LOCATION",         # 2. Geography < state
    "DATE_TIME",        # 3. Dates
    "PHONE_NUMBER",     # 4. Phone
    "PHONE_NUMBER",     # 5. Fax (same detector)
    "EMAIL_ADDRESS",    # 6. Email
    "US_SSN",           # 7. SSN
    "MEDICAL_LICENSE",  # 8. MRN (custom)
    "US_BANK_NUMBER",   # 9. Health plan ID
    "US_BANK_NUMBER",   # 10. Account numbers
    "US_DRIVER_LICENSE", # 11. License/cert numbers
    "IP_ADDRESS",       # 15. IP addresses
    "URL",              # 14. URLs
]

# Deduplicated list of entities to request from Presidio
PRESIDIO_ENTITIES = list(set(SAFE_HARBOR_ENTITIES))


@dataclass
class PhiEntity:
    """A detected PHI entity."""

    entity_type: str
    text: str
    start: int
    end: int
    score: float


class PhiDetector:
    """Detects PHI in text using Presidio."""

    def __init__(self, language: str = "en", score_threshold: float = 0.7):
        self.language = language
        self.score_threshold = score_threshold
        self._analyzer = AnalyzerEngine()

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

        # Sort by position (start descending for safe replacement)
        entities.sort(key=lambda e: e.start)
        return entities
