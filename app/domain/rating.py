"""Turn criterion results into the overall rating, its confidence and the key observations.

- Score: weighted mean of the assessed criteria; weights re-normalised over what could be assessed
  (D6), so a "not assessable" criterion neither helps nor hurts.
- Rating: cut-offs on that score. PROVISIONAL until calibrated on the labelled samples (B11).
- Confidence (D6, D7): lowered by a non-English transcript, local transcription, or a rubric that
  could only partly be assessed. The reasons are listed so the page can explain them.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from enum import Enum

from app.domain.language import LanguageBand
from app.domain.models import TranscriptSource
from app.domain.rubric import RUBRIC, CriterionKind, CriterionResult, CriterionStatus, Observation


class Rating(Enum):
    POOR = "Poor"
    AVERAGE = "Average"
    GOOD = "Good"
    EXCELLENT = "Excellent"


class Confidence(Enum):
    HIGH = "High"
    MEDIUM = "Medium"
    LOW = "Low"


DEFAULT_WEIGHTS: dict[str, float] = {c.id: c.weight for c in RUBRIC}


@dataclass(frozen=True)
class RatingPolicy:
    weights: Mapping[str, float] = field(default_factory=lambda: dict(DEFAULT_WEIGHTS))
    # score >= average -> Average, >= good -> Good, >= excellent -> Excellent (PROVISIONAL, B11)
    average: float = 2.9
    good: float = 3.6
    excellent: float = 4.2
    medium_coverage: float = 0.7  # assessable share of weight below this -> at most Medium
    low_coverage: float = 0.5  # below this -> Low

    def rating(self, score: float) -> Rating:
        if score >= self.excellent:
            return Rating.EXCELLENT
        if score >= self.good:
            return Rating.GOOD
        if score >= self.average:
            return Rating.AVERAGE
        return Rating.POOR


@dataclass(frozen=True)
class KeyObservation:
    criterion: str
    score: int
    observation: Observation


@dataclass(frozen=True)
class Assessment:
    rating: Rating | None  # None only when nothing could be assessed
    score: float | None  # weighted mean, 1..5
    confidence: Confidence
    confidence_reasons: tuple[str, ...]
    coverage: float  # share of the rubric's weight that could be assessed
    criteria: tuple[CriterionResult, ...]
    strengths: tuple[KeyObservation, ...]
    weaknesses: tuple[KeyObservation, ...]


def rate(
    results: tuple[CriterionResult, ...],
    policy: RatingPolicy = RatingPolicy(),
    language: LanguageBand = LanguageBand.HIGH,
    source: TranscriptSource = TranscriptSource.VTT,
) -> Assessment:
    scorable = {c.id for c in RUBRIC if c.kind is not CriterionKind.INFO and policy.weights.get(c.id, 0) > 0}
    total_weight = sum(policy.weights[c] for c in scorable)
    assessed = [r for r in results if r.status is CriterionStatus.ASSESSED and r.criterion in scorable]
    weight = sum(policy.weights[r.criterion] for r in assessed)
    score = sum(policy.weights[r.criterion] * r.score for r in assessed) / weight if weight else None
    coverage = weight / total_weight if total_weight else 0.0

    reasons: list[str] = []
    level = Confidence.HIGH
    if language is LanguageBand.LOW:
        level = Confidence.LOW
        reasons.append("Most of the transcript is not readable English, so the spoken-content criteria "
                       "could not be judged.")
    elif language is LanguageBand.MEDIUM:
        level = Confidence.MEDIUM
        reasons.append("Parts of the transcript are not readable English.")
    if source is TranscriptSource.ASR:
        level = _lower(level, Confidence.MEDIUM)
        reasons.append("No transcript was uploaded; it was made by local speech recognition without "
                       "speaker names.")
    if coverage < policy.low_coverage:
        level = Confidence.LOW
        reasons.append(f"Only {coverage:.0%} of the rubric could be assessed.")
    elif coverage < policy.medium_coverage:
        level = _lower(level, Confidence.MEDIUM)
        reasons.append(f"Only {coverage:.0%} of the rubric could be assessed.")

    ranked = sorted(assessed, key=lambda r: (r.score, -policy.weights[r.criterion]))
    weaknesses = tuple(_key(r) for r in ranked if r.score <= 3)[:3]
    strengths = tuple(_key(r) for r in reversed(ranked) if r.score >= 4)[:3]
    return Assessment(
        rating=policy.rating(score) if score is not None else None,
        score=score,
        confidence=level,
        confidence_reasons=tuple(reasons),
        coverage=coverage,
        criteria=results,
        strengths=strengths,
        weaknesses=weaknesses,
    )


def _lower(current: Confidence, cap: Confidence) -> Confidence:
    order = [Confidence.HIGH, Confidence.MEDIUM, Confidence.LOW]
    return max(current, cap, key=order.index)


def _key(result: CriterionResult) -> KeyObservation:
    first = result.observations[0] if result.observations else Observation("(no detail)")
    return KeyObservation(result.criterion, result.score or 0, first)
