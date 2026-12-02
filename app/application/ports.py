"""Ports: the small interfaces the use cases need from the outside world (ARCHITECTURE.md section 4).

Ports are added slice by slice, when the first use needs them.
"""

from __future__ import annotations

from contextlib import AbstractContextManager
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

from app.domain.models import Transcript, Vocabulary

__all__ = [
    "ExtractedMedia",
    "Frame",
    "MediaError",
    "MediaExtractor",
    "TranscriptReader",
    "Vocabulary",
    "Workspace",
]


class TranscriptReader(Protocol):
    """Reads an uploaded transcript file into a raw Transcript."""

    def read(self, path: Path) -> Transcript: ...


# ---------------------------------------------------------------- media


class MediaError(Exception):
    """The recording cannot be read at all (no usable audio or video). Messages never contain paths."""


@dataclass(frozen=True)
class Frame:
    timestamp: float  # seconds from the start of the recording
    path: Path


@dataclass(frozen=True)
class ExtractedMedia:
    duration: float
    has_audio: bool
    has_video: bool
    audio_path: Path | None  # 16 kHz mono WAV, or None if there is no usable audio
    frames: tuple[Frame, ...]
    problems: tuple[str, ...] = ()  # non-fatal issues, e.g. "audio extraction failed"


class MediaExtractor(Protocol):
    """Extracts audio and sampled frames from a recording into out_dir (local processing only)."""

    def extract(self, video_path: Path, out_dir: Path) -> ExtractedMedia: ...


class Workspace(Protocol):
    """Gives each analysis run its own folder, always deleted afterwards (data rule)."""

    def run_folder(self) -> AbstractContextManager[Path]: ...
