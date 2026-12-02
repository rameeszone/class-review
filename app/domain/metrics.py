"""Measured numbers, with timestamps so observations can cite them. Pure Python."""

from __future__ import annotations

import statistics
from dataclasses import dataclass


@dataclass(frozen=True)
class FrameObservation:
    """What one sampled frame shows about the teacher's tile."""

    timestamp: float
    teacher_face: bool
    face_brightness: float | None = None  # mean grey level of the face, 0..255
    background_similarity: float | None = None  # colour-histogram correlation with the reference, -1..1


@dataclass(frozen=True)
class Absence:
    start: float
    seconds: float


@dataclass(frozen=True)
class VisualMetrics:
    frames: int
    teacher_tile_found: bool
    face_visible_ratio: float
    longest_absence: Absence | None
    face_brightness_median: float | None
    background_similarity: float | None  # whole-recording background vs reference, -1..1
    observations: tuple[FrameObservation, ...]


MIN_FACE_FRAMES = 10  # fewer frames with the teacher's face -> brightness/background are not reported


def summarise_visual(
    observations: tuple[FrameObservation, ...],
    teacher_tile_found: bool,
    background_similarity: float | None = None,
    min_face_frames: int = MIN_FACE_FRAMES,
) -> VisualMetrics:
    """Aggregate per-frame observations (criteria 7, 8, 9).

    Brightness is the median over the frames showing the teacher's face. The background similarity is
    computed by the analyser on the averaged background histogram (steadier than a median of noisy
    per-frame scores: measured in B6). With fewer than `min_face_frames` face frames both are None
    (too few to judge), not a noisy number.
    """
    n = len(observations)
    gaps = [b.timestamp - a.timestamp for a, b in zip(observations, observations[1:], strict=False)]
    interval = statistics.median(gaps) if gaps else 0.0

    longest: Absence | None = None
    run_start: float | None = None
    run_frames = 0
    for obs in (*observations, None):
        if obs is not None and not obs.teacher_face:
            run_start = obs.timestamp if run_frames == 0 else run_start
            run_frames += 1
            continue
        if run_frames and (longest is None or run_frames * interval > longest.seconds):
            longest = Absence(start=run_start or 0.0, seconds=run_frames * interval)
        run_frames = 0

    brightness = [o.face_brightness for o in observations if o.face_brightness is not None]
    return VisualMetrics(
        frames=n,
        teacher_tile_found=teacher_tile_found,
        face_visible_ratio=sum(o.teacher_face for o in observations) / n if n else 0.0,
        longest_absence=longest,
        face_brightness_median=statistics.median(brightness) if len(brightness) >= min_face_frames else None,
        background_similarity=background_similarity if len(brightness) >= min_face_frames else None,
        observations=observations,
    )
