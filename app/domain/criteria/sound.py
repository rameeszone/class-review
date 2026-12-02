"""Criterion 12: sound and connection problems.

On the samples, repeated "can you hear me?" checks by the teacher (6 in each quality-issue class vs
0 to 2 elsewhere) were a stronger signal than explicit complaints (B7). Both count.
"""

from __future__ import annotations

from dataclasses import dataclass

from app.domain.metrics import TranscriptMetrics
from app.domain.rubric import CriterionResult, Observation, assessed, clock, not_assessable, score_from


@dataclass(frozen=True)
class SoundThresholds:  # provisional, calibrated in B11
    routine_checks: int = 2  # checks beyond this many count as problems
    issues: tuple[float, float, float, float] = (1, 3, 5, 7)  # 0 issues -> 5, 1-2 -> 4, ..., >= 7 -> 1


def sound_and_connection(m: TranscriptMetrics, t: SoundThresholds = SoundThresholds()) -> CriterionResult:
    if m.total_words == 0:
        return not_assessable("C12", "The transcript is empty.")
    extra_checks = max(0, m.teacher_sound_checks - t.routine_checks)
    issues = len(m.sound_problems) + extra_checks
    score = score_from(issues, t.issues, higher_is_better=False)

    obs = [Observation(f'{e.role} at {clock(e.timestamp)}: "{_short(e.text)}"', e.timestamp)
           for e in m.sound_problems[:3]]
    if m.teacher_sound_checks > t.routine_checks:
        obs.append(Observation(f'The teacher asked whether students could hear or see them '
                               f"{m.teacher_sound_checks} times."))
    if not obs:
        obs.append(Observation("No complaints about sound or connection in the transcript."))
    return assessed("C12", score, *obs)


def _short(text: str, limit: int = 90) -> str:
    return text if len(text) <= limit else text[:limit].rsplit(" ", 1)[0] + "…"
