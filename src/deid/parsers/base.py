"""Base parser interface."""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from pathlib import Path


@dataclass
class TextSegment:
    """A piece of text to scan for PHI, with metadata about where it came from."""

    text: str
    source_key: str  # e.g., "row:3:col:patient_name" or "path:$.patient.name"
    metadata: dict = field(default_factory=dict)
    known_phi_type: str | None = None  # If set, skip detection and transform directly


class BaseParser(ABC):
    """Base class for format-specific parsers."""

    @abstractmethod
    def parse(self, path: Path) -> list[TextSegment]:
        """Extract text segments from a file for PHI detection."""

    @abstractmethod
    def reconstruct(self, path: Path, segments: list[TextSegment]) -> str:
        """Rebuild the file content from transformed segments."""
