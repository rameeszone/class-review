"""YuNet loads and runs (no real faces are used in tests; run scripts/fetch_models.sh first)."""

from pathlib import Path

import numpy as np
import pytest

from app.adapters.vision.yunet_face_detector import YuNetFaceDetector

MODEL = Path(__file__).resolve().parents[2] / "models" / "face_detection_yunet_2023mar.onnx"
pytestmark = [pytest.mark.integration,
              pytest.mark.skipif(not MODEL.exists(), reason="YuNet model not fetched")]


def test_no_faces_in_a_synthetic_pattern():
    image = np.zeros((360, 640, 3), np.uint8)
    image[:, ::40] = 255  # vertical stripes
    assert YuNetFaceDetector(MODEL).detect(image) == []


def test_missing_model_gives_a_clear_error(tmp_path):
    with pytest.raises(FileNotFoundError, match="fetch_models"):
        YuNetFaceDetector(tmp_path / "missing.onnx")
