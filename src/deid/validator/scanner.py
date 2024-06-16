"""Validation scanner — rescan de-identified output for residual PHI."""

from pathlib import Path

from deid.detector.engine import PhiDetector


def scan_for_phi(file_path: Path, score_threshold: float = 0.7) -> list[dict]:
    """Scan a file for any remaining PHI. Returns list of findings."""
    text = file_path.read_text()
    detector = PhiDetector(score_threshold=score_threshold)
    entities = detector.detect(text)

    return [
        {
            "type": e.entity_type,
            "text": e.text,
            "start": e.start,
            "end": e.end,
            "score": e.score,
        }
        for e in entities
    ]
