"""Main pipeline orchestrator — ties detection, transformation, and mapping together."""

from __future__ import annotations

import uuid
from pathlib import Path

from deid.detector.engine import PhiDetector
from deid.mapping.store import MappingStore
from deid.transformer.engine import Transformer


def run_pipeline(
    input_path: Path,
    output_path: Path,
    mapping_path: Path,
    format_hint: str = "auto",
    mode: str = "pseudonymize",
    score_threshold: float = 0.35,
    seed: int | None = None,
    date_shift_days: int = 0,
) -> dict:
    """Run the full de-identification pipeline on a file.

    Returns a summary dict with counts.
    """
    # For Phase 1, we only handle free text
    text = input_path.read_text()

    # Detect PHI
    detector = PhiDetector(score_threshold=score_threshold)
    entities = detector.detect(text)

    # Transform
    transformer = Transformer(mode=mode, seed=seed, date_shift_days=date_shift_days)
    result_text, mappings = transformer.transform(text, entities)

    # Save output
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(result_text)

    # Save mappings
    session_id = str(uuid.uuid4())
    store = MappingStore(mapping_path)
    store.save_mappings(session_id, mappings)
    store.close()

    return {
        "session_id": session_id,
        "entities_found": len(entities),
        "entities_transformed": len(mappings),
        "input_path": str(input_path),
        "output_path": str(output_path),
        "mapping_path": str(mapping_path),
    }
