"""Ports: the small interfaces the use cases need from the outside world (ARCHITECTURE.md section 4).

Ports are added slice by slice, when the first use needs them.
"""

from __future__ import annotations

from contextlib import AbstractContextManager
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

from app.domain.language import LanguageReport
from app.domain.metrics import AudioMetrics, TranscriptMetrics, VisualMetrics
from app.domain.models import AnonymisedTranscript, Transcript, Vocabulary
from app.domain.rubric import CriterionResult

__all__ = [
    "AudioAnalyser",
    "CriterionJudge",
    "ExtractedMedia",
    "LLMClient",
    "LLMError",
    "FaceBox",
    "FaceDetector",
    "Frame",
    "FrameAnalyser",
    "MediaError",
    "MediaExtractor",
    "Transcriber",
    "TranscriptReader",
    "Vocabulary",
    "Workspace",
]


class TranscriptReader(Protocol):
    """Reads an uploaded transcript file into a raw Transcript."""

    def read(self, path: Path) -> Transcript: ...


class Transcriber(Protocol):
    """Transcribes the 16 kHz mono WAV locally (D7) into a Transcript without speaker names."""

    def transcribe(self, audio_path: Path) -> Transcript: ...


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


# ---------------------------------------------------------------- vision


@dataclass(frozen=True)
class FaceBox:
    """A detected face; position and size as fractions (0..1) of the image width/height."""

    x: float
    y: float
    w: float
    h: float
    score: float

    @property
    def centre(self) -> tuple[float, float]:
        return self.x + self.w / 2, self.y + self.h / 2


class FaceDetector(Protocol):
    """Finds faces in one image (a BGR pixel array as loaded by the vision adapters)."""

    def detect(self, image: object) -> list[FaceBox]: ...


class FrameAnalyser(Protocol):
    """Turns the sampled frames into visual measurements (criteria 7, 8, 9)."""

    def analyse(self, frames: tuple[Frame, ...]) -> VisualMetrics: ...


# ---------------------------------------------------------------- audio


class LLMError(Exception):
    """The LLM call failed or returned unusable output. Messages never contain prompt text."""


class LLMClient(Protocol):
    """Provider-neutral: one request, JSON out. Each provider is one adapter implementing this (D15).

    The prompts must contain only anonymised text and numbers (the judge guarantees this).
    """

    def complete_json(self, system: str, user: str, schema: dict) -> dict: ...


class CriterionJudge(Protocol):
    """Judges the spoken-content criteria (C1 to C5, and the tone half of C6) from the transcript."""

    def judge(
        self, transcript: AnonymisedTranscript, facts: TranscriptMetrics, language: LanguageReport
    ) -> tuple[CriterionResult, ...]: ...


class AudioAnalyser(Protocol):
    """Loudness and silence from the 16 kHz mono WAV (criterion 6, and context for 11/12).

    teacher_spans: (start, end) seconds of the teacher's speech, from the transcript; empty when unknown.
    """

    def analyse(self, audio_path: Path, teacher_spans: tuple[tuple[float, float], ...]) -> AudioMetrics: ...
