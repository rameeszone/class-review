"""How much of a transcript is readable English (decision D6). Pure domain rule.

Zoom's ASR writes non-English speech (e.g. Malayalam) as made-up English-looking words, so the share
of words found in an English lexicon tells us how far the transcript can be trusted:
HIGH -> normal; MEDIUM -> the LLM is warned; LOW -> transcript criteria are "not assessable".
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from enum import Enum

from app.domain.models import AnonymisedTranscript, Vocabulary

_MASK_OR_ROLE = re.compile(r"\[[A-Z]+\]|\bS\d+\b")
_WORD = re.compile(r"[^\W\d_]{2,}")  # 2+ letters: single letters say nothing about the language


class LanguageBand(Enum):
    HIGH = "high"
    MEDIUM = "medium"
    LOW = "low"


@dataclass(frozen=True)
class LanguageThresholds:
    """coverage >= high -> HIGH; coverage < low -> LOW; otherwise MEDIUM."""

    high: float
    low: float

    def __post_init__(self) -> None:
        if not 0.0 <= self.low <= self.high <= 1.0:
            raise ValueError("need 0 <= low <= high <= 1")

    def band(self, coverage: float) -> LanguageBand:
        if coverage >= self.high:
            return LanguageBand.HIGH
        if coverage < self.low:
            return LanguageBand.LOW
        return LanguageBand.MEDIUM


@dataclass(frozen=True)
class WindowCoverage:
    start: float
    end: float
    words: int
    coverage: float | None  # None when the window has too few words to judge


@dataclass(frozen=True)
class LanguageReport:
    coverage: float
    words: int
    band: LanguageBand
    windows: tuple[WindowCoverage, ...]
    thresholds: LanguageThresholds

    @property
    def unreliable_windows(self) -> tuple[WindowCoverage, ...]:
        """Windows whose coverage is below the LOW threshold (where the transcript can't be trusted)."""
        return tuple(w for w in self.windows if w.coverage is not None and w.coverage < self.thresholds.low)


def _words(text: str) -> list[str]:
    return _WORD.findall(_MASK_OR_ROLE.sub(" ", text))


def assess_language(
    transcript: AnonymisedTranscript,
    lexicon: Vocabulary,
    thresholds: LanguageThresholds,
    window_seconds: float = 300.0,
    min_window_words: int = 20,
) -> LanguageReport:
    """Overall English coverage and band, plus coverage per time window."""
    per_window: dict[int, list[bool]] = {}
    for seg in transcript.segments:
        hits = [lexicon.is_common(w) for w in _words(seg.text)]
        per_window.setdefault(int(seg.start // window_seconds), []).extend(hits)

    all_hits = [h for hits in per_window.values() for h in hits]
    coverage = sum(all_hits) / len(all_hits) if all_hits else 0.0
    windows = tuple(
        WindowCoverage(
            start=i * window_seconds,
            end=(i + 1) * window_seconds,
            words=len(hits),
            coverage=sum(hits) / len(hits) if len(hits) >= min_window_words else None,
        )
        for i, hits in sorted(per_window.items())
    )
    return LanguageReport(
        coverage=coverage,
        words=len(all_hits),
        band=thresholds.band(coverage) if all_hits else LanguageBand.LOW,
        windows=windows,
        thresholds=thresholds,
    )
