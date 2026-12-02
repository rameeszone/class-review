"""Criterion 6, the measured half (voice energy). The LLM adds the tone half in B9.

Absolute loudness depends on the teacher's microphone, so this is a hint (low weight), and the text
says so.
"""

from __future__ import annotations

from dataclasses import dataclass

from app.domain.metrics import AudioMetrics
from app.domain.rubric import CriterionResult, Observation, assessed, not_assessable, score_from


@dataclass(frozen=True)
class AudioThresholds:  # provisional, calibrated in B11
    loudness_db: tuple[float, float, float, float] = (-27.0, -26.0, -25.0, -23.5)
    monotone_variation_db: float = 4.2  # below this, one point off


def voice_energy(m: AudioMetrics | None, t: AudioThresholds = AudioThresholds()) -> CriterionResult:
    if m is None or m.teacher_loudness_db is None:
        return not_assessable("C6", "No usable audio of the teacher.")
    score = score_from(m.teacher_loudness_db, t.loudness_db)
    level = ("quiet" if m.teacher_loudness_db < t.loudness_db[1]
             else "moderate" if m.teacher_loudness_db < t.loudness_db[3] else "clear and strong")
    who = "The teacher's voice" if m.teacher_only else "The recording's sound (teacher not separated)"
    obs = [Observation(f"{who} is {level} (median {m.teacher_loudness_db:.1f} dBFS; depends partly on "
                       "the microphone).")]
    if m.teacher_variation_db is not None and m.teacher_variation_db < t.monotone_variation_db:
        score -= 1
        obs.append(Observation(f"Little loudness variation within sentences "
                               f"({m.teacher_variation_db:.1f} dB): the delivery may sound flat."))
    return assessed("C6", score, *obs)
