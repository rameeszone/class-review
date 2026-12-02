"""Criterion 11: the teacher is present throughout (no long silent stretches, does not leave early)."""

from __future__ import annotations

from dataclasses import dataclass

from app.domain.metrics import TranscriptMetrics
from app.domain.rubric import CriterionResult, Observation, assessed, clock, not_assessable


@dataclass(frozen=True)
class PresenceThresholds:  # provisional, calibrated in B11
    long_silence_minutes: float = 10.0  # -2
    medium_silence_minutes: float = 5.0  # -1
    many_silences: int = 2  # this many >= 3-min stretches: -1
    left_early_minutes: float = 5.0  # -2
    left_very_early_minutes: float = 10.0  # score 1


def teacher_presence(m: TranscriptMetrics, t: PresenceThresholds = PresenceThresholds()) -> CriterionResult:
    if m.teacher_last_spoke is None:
        return not_assessable("C11", "The teacher's speech could not be identified (the transcript has no "
                                     "speaker names, e.g. no .vtt was uploaded).")
    score = 5
    longest = max((s.seconds for s in m.teacher_silences), default=0.0) / 60
    if longest >= t.long_silence_minutes:
        score -= 2
    elif longest >= t.medium_silence_minutes:
        score -= 1
    if len(m.teacher_silences) >= t.many_silences:
        score -= 1
    if m.minutes_after_teacher_last_spoke >= t.left_very_early_minutes:
        score = 1
    elif m.minutes_after_teacher_last_spoke >= t.left_early_minutes:
        score -= 2

    obs = []
    if m.minutes_after_teacher_last_spoke >= t.left_early_minutes:  # the most serious finding goes first
        obs.append(Observation(f"The teacher's last words are at {clock(m.teacher_last_spoke)}, "
                               f"{m.minutes_after_teacher_last_spoke:.0f} min before the recording ends.",
                               m.teacher_last_spoke))
    obs += [Observation(f"No teacher speech for {s.seconds / 60:.0f} min ({clock(s.start)} to "
                        f"{clock(s.start + s.seconds)}).", s.start)
            for s in sorted(m.teacher_silences, key=lambda s: -s.seconds)[:3]]
    if not obs:
        obs.append(Observation("The teacher speaks throughout; no silent stretch of 3 minutes or more."))
    return assessed("C11", score, *obs,
                    reason="Silent stretches may be planned practice or game time.")
