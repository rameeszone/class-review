"""YuNet face detector via OpenCV 5 (implements ports.FaceDetector; decision D3). Local only."""

from __future__ import annotations

from pathlib import Path

import cv2

from app.application.ports import FaceBox


class YuNetFaceDetector:
    def __init__(self, model_path: Path, score_threshold: float = 0.7) -> None:
        if not model_path.exists():
            raise FileNotFoundError("YuNet model missing: run scripts/fetch_models.sh")
        self._detector = cv2.FaceDetectorYN.create(
            str(model_path), "", (320, 320), score_threshold, 0.3, 5000
        )

    def detect(self, image: object) -> list[FaceBox]:
        h, w = image.shape[:2]  # type: ignore[attr-defined]
        self._detector.setInputSize((w, h))
        _, faces = self._detector.detect(image)
        if faces is None:
            return []
        return [FaceBox(x=f[0] / w, y=f[1] / h, w=f[2] / w, h=f[3] / h, score=float(f[-1])) for f in faces]
