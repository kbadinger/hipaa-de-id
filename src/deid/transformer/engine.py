"""Transformation engine — applies strategies to detected PHI entities."""

from __future__ import annotations

from deid.detector.engine import PhiEntity
from deid.transformer.strategies import RedactStrategy, TransformStrategy


class Transformer:
    """Transforms detected PHI entities in text."""

    def __init__(self, mode: str = "pseudonymize", seed: int | None = None, date_shift_days: int = 0):
        if mode == "pseudonymize":
            self._strategy = TransformStrategy(seed=seed, date_shift_days=date_shift_days)
        else:
            self._strategy = RedactStrategy()

    def transform(self, text: str, entities: list[PhiEntity]) -> tuple[str, list[dict]]:
        """Replace PHI entities in text. Returns (transformed_text, mappings)."""
        # Sort entities by start position descending so replacements don't shift indices
        sorted_entities = sorted(entities, key=lambda e: e.start, reverse=True)

        mappings = []
        result = text

        for entity in sorted_entities:
            replacement = self._strategy.transform(entity.entity_type, entity.text)
            result = result[:entity.start] + replacement + result[entity.end:]
            mappings.append({
                "original": entity.text,
                "replacement": replacement,
                "entity_type": entity.entity_type,
                "score": entity.score,
            })

        return result, mappings

    def transform_value(self, entity_type: str, value: str) -> str:
        """Transform a single known PHI value directly (no text positioning needed)."""
        return self._strategy.transform(entity_type, value)
