"""Criteria 7 (teacher's face visible), 8 (branded background), 9 (lighting) from VisualMetrics.

Wording rule (B6): Zoom shows another layout before screen sharing, so we say "no face in the
teacher's tile", never "camera off".
"""

from __future__ import annotations

from dataclasses import dataclass

from app.domain.metrics import VisualMetrics
from app.domain.rubric import CriterionResult, Observation, assessed, clock, not_assessable, score_from


@dataclass(frozen=True)
class VisualThresholds:  # provisional, calibrated in B11
    face_ratio: tuple[float, float, float, float] = (0.10, 0.20, 0.35, 0.50)
    report_absence_minutes: float = 5.0
    background: tuple[float, float, float, float] = (0.30, 0.50, 0.65, 0.80)
    brightness: tuple[float, float, float, float] = (55.0, 65.0, 75.0, 90.0)


def face_visible(m: VisualMetrics, t: VisualThresholds = VisualThresholds()) -> CriterionResult:
    if m.frames == 0:
        return not_assessable("C7", "The recording has no usable video.")
    if not m.teacher_tile_found:
        return assessed("C7", 1, Observation("No face was detected in any sampled frame of the recording."))
    obs = [Observation(f"The teacher's face was visible in the speaker tile in "
                       f"{m.face_visible_ratio:.0%} of the sampled frames (one every 30 s).")]
    gap = m.longest_absence
    if gap and gap.seconds >= t.report_absence_minutes * 60:
        obs.append(Observation(
            f"No face in the teacher's tile from {clock(gap.start)} to {clock(gap.start + gap.seconds)} "
            f"({gap.seconds / 60:.0f} min).", gap.start))
    return assessed("C7", score_from(m.face_visible_ratio, t.face_ratio), *obs)


def background(m: VisualMetrics, t: VisualThresholds = VisualThresholds()) -> CriterionResult:
    if m.background_similarity is None:
        return not_assessable("C8", "Too few frames show the teacher's face to judge the background.")
    s = m.background_similarity
    if s >= t.background[2]:
        text = f"The area around the teacher matches the 8x8 branded background (similarity {s:.2f})."
    elif s >= t.background[0]:
        text = f"The area around the teacher only partly matches the 8x8 branded background ({s:.2f})."
    else:
        text = (f"The area around the teacher does not match the 8x8 branded background ({s:.2f}): "
                "the branded background was probably not used.")
    return assessed("C8", score_from(s, t.background), Observation(text),
                    reason="Colour comparison with a reference; medium confidence.")


def lighting(m: VisualMetrics, t: VisualThresholds = VisualThresholds()) -> CriterionResult:
    if m.face_brightness_median is None:
        return not_assessable("C9", "Too few frames show the teacher's face to judge the lighting.")
    b = m.face_brightness_median
    quality = "dim" if b < t.brightness[1] else "adequate" if b < t.brightness[3] else "good"
    return assessed("C9", score_from(b, t.brightness),
                    Observation(f"The teacher's face is {quality}ly lit (median brightness {b:.0f} of 255)."
                                if quality != "good" else
                                f"The teacher's face is well lit (median brightness {b:.0f} of 255)."))
