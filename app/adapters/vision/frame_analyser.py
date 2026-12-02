"""Visual measurements from sampled frames (implements ports.FrameAnalyser). Local only.

Zoom recordings of these classes show the shared board with the speaker's tile in a fixed place
(top right in 11 of 12 samples). The teacher's tile is found as the most frequent face position;
per frame we record whether a face is there, how bright it is (lighting) and how closely the colours
around it match the reference background (the company's branded background).
"""

from __future__ import annotations

import json
from collections import Counter
from pathlib import Path

import cv2
import numpy as np

from app.application.ports import FaceBox, FaceDetector, Frame
from app.domain.metrics import FrameObservation, VisualMetrics, summarise_visual

HIST_BINS = (18, 8)  # hue x saturation
_CELL = 0.1  # grid used to find the most frequent face position
_MATCH_DISTANCE = 0.08  # a face this close to the tile centre counts as the teacher's tile


def background_histogram(image: np.ndarray, face: FaceBox) -> np.ndarray:
    """Hue/saturation histogram (sums to 1) of the area around a face, the face itself masked out."""
    H, W = image.shape[:2]
    x, y, w, h = face.x * W, face.y * H, face.w * W, face.h * H
    x0, y0 = max(0, int(x - 1.2 * w)), max(0, int(y - 0.8 * h))
    x1, y1 = min(W, int(x + 2.2 * w)), min(H, int(y + 2.0 * h))
    roi = image[y0:y1, x0:x1]
    mask = np.full(roi.shape[:2], 255, np.uint8)
    mask[max(0, int(y - y0)):max(0, int(y - y0 + h)), max(0, int(x - x0)):max(0, int(x - x0 + w))] = 0
    hsv = cv2.cvtColor(roi, cv2.COLOR_BGR2HSV)
    hist = cv2.calcHist([hsv], [0, 1], mask, list(HIST_BINS), [0, 180, 0, 256])
    total = float(hist.sum())
    return (hist / total).flatten() if total else hist.flatten()


def find_teacher_tile(all_faces: list[list[FaceBox]]) -> tuple[float, float] | None:
    """Centre of the most frequent face position over all frames (the speaker tile), or None."""

    def cell(f: FaceBox) -> tuple[float, float]:
        return round(f.centre[0] / _CELL) * _CELL, round(f.centre[1] / _CELL) * _CELL

    cells = Counter(cell(f) for faces in all_faces for f in faces)
    if not cells:
        return None
    best = cells.most_common(1)[0][0]
    centres = [f.centre for faces in all_faces for f in faces if cell(f) == best]
    return float(np.mean([c[0] for c in centres])), float(np.mean([c[1] for c in centres]))


def teacher_face(faces: list[FaceBox], tile: tuple[float, float] | None) -> FaceBox | None:
    """The most confident face inside the teacher's tile in one frame, or None."""
    if tile is None:
        return None
    near = [f for f in faces
            if max(abs(f.centre[0] - tile[0]), abs(f.centre[1] - tile[1])) <= _MATCH_DISTANCE]
    return max(near, key=lambda f: f.score, default=None)


def load_reference(path: Path) -> np.ndarray | None:
    if not path.exists():
        return None
    data = json.loads(path.read_text(encoding="utf-8"))
    return np.asarray(data["histogram"], dtype=np.float32)


class OpenCvFrameAnalyser:
    def __init__(self, detector: FaceDetector, reference: np.ndarray | None) -> None:
        self._detector = detector
        self._reference = reference

    def analyse(self, frames: tuple[Frame, ...]) -> VisualMetrics:
        detections: list[tuple[Frame, np.ndarray | None, list[FaceBox]]] = []
        for frame in frames:
            image = cv2.imread(str(frame.path))
            detections.append((frame, image, self._detector.detect(image) if image is not None else []))

        tile = find_teacher_tile([faces for _, _, faces in detections])
        observations, histograms = [], []
        for frame, image, faces in detections:
            observation, histogram = self._observe(frame, image, faces, tile)
            observations.append(observation)
            if histogram is not None:
                histograms.append(histogram)

        overall = None
        if self._reference is not None and histograms:
            mean = np.mean(histograms, axis=0).astype(np.float32)
            overall = float(cv2.compareHist(mean, self._reference, cv2.HISTCMP_CORREL))
        return summarise_visual(tuple(observations), teacher_tile_found=tile is not None,
                                background_similarity=overall)

    def _observe(self, frame: Frame, image: np.ndarray | None, faces: list[FaceBox],
                 tile: tuple[float, float] | None) -> tuple[FrameObservation, np.ndarray | None]:
        face = teacher_face(faces, tile)
        if face is None or image is None:
            return FrameObservation(timestamp=frame.timestamp, teacher_face=False), None

        H, W = image.shape[:2]
        x0, y0 = max(0, int(face.x * W)), max(0, int(face.y * H))
        crop = image[y0:y0 + max(1, int(face.h * H)), x0:x0 + max(1, int(face.w * W))]
        brightness = float(cv2.cvtColor(crop, cv2.COLOR_BGR2GRAY).mean()) if crop.size else None
        histogram = background_histogram(image, face)
        similarity = None
        if self._reference is not None:
            similarity = float(cv2.compareHist(histogram, self._reference, cv2.HISTCMP_CORREL))
        return FrameObservation(frame.timestamp, True, brightness, similarity), histogram
