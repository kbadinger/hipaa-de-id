"""Free text parser — pass-through for plain text files."""

from __future__ import annotations

from pathlib import Path

from deid.parsers.base import BaseParser, TextSegment


class TextParser(BaseParser):
    """Treats the entire file as a single text segment."""

    def parse(self, path: Path) -> list[TextSegment]:
        return [TextSegment(text=path.read_text(), source_key="full_text")]

    def reconstruct(self, path: Path, segments: list[TextSegment]) -> str:
        return segments[0].text
