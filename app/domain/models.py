"""Core domain types. Pure Python: no I/O, no third-party imports."""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Protocol


class TranscriptSource(Enum):
    """Where a transcript came from (affects confidence, D7)."""

    VTT = "uploaded VTT"
    ASR = "local transcription"


class RoleKind(Enum):
    TEACHER = "teacher"
    STUDENT = "student"
    UNKNOWN = "unknown"


@dataclass(frozen=True)
class Role:
    """An anonymous participant role: Teacher, S1..Sn, or Unknown."""

    kind: RoleKind
    number: int = 0

    @property
    def label(self) -> str:
        if self.kind is RoleKind.TEACHER:
            return "Teacher"
        if self.kind is RoleKind.STUDENT:
            return f"S{self.number}"
        return "Unknown"


TEACHER = Role(RoleKind.TEACHER)
UNKNOWN = Role(RoleKind.UNKNOWN)


@dataclass(frozen=True)
class Segment:
    """One timed utterance of the raw (not anonymised) transcript."""

    start: float
    end: float
    speaker: str | None
    text: str


@dataclass(frozen=True)
class Transcript:
    """Raw transcript. Contains real names: must never be sent to an LLM."""

    segments: tuple[Segment, ...]
    source: TranscriptSource

    @property
    def duration(self) -> float:
        return max((s.end for s in self.segments), default=0.0)


@dataclass(frozen=True)
class AnonymisedSegment:
    start: float
    end: float
    role: Role
    text: str


# Only domain.anonymise holds this key, so only the anonymiser can build an AnonymisedTranscript.
# This is the type gate of ARCHITECTURE.md section 6: raw text cannot reach the LLM by accident.
_ANONYMISER_KEY = object()


@dataclass(frozen=True)
class AnonymisedTranscript:
    """Transcript with names replaced by roles or [NAME]. The only text type the LLM side accepts."""

    segments: tuple[AnonymisedSegment, ...]
    source: TranscriptSource
    _key: object = field(repr=False, compare=False, default=None)

    def __post_init__(self) -> None:
        if self._key is not _ANONYMISER_KEY:
            raise TypeError("AnonymisedTranscript can only be created by domain.anonymise.anonymise()")

    @property
    def duration(self) -> float:
        return max((s.end for s in self.segments), default=0.0)


class Vocabulary(Protocol):
    """Knows which words are ordinary words (kept) rather than possible names (masked).

    Defined in the domain because domain rules use it; application.ports re-exports it,
    and an adapter implements it.
    """

    def is_common(self, word: str) -> bool: ...
