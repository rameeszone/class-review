"""Ports: the small interfaces the use cases need from the outside world (ARCHITECTURE.md section 4).

Ports are added slice by slice, when the first use needs them.
"""

from __future__ import annotations

from pathlib import Path
from typing import Protocol

from app.domain.models import Transcript, Vocabulary

__all__ = ["TranscriptReader", "Vocabulary"]


class TranscriptReader(Protocol):
    """Reads an uploaded transcript file into a raw Transcript."""

    def read(self, path: Path) -> Transcript: ...
