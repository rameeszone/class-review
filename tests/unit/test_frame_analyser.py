"""OpenCvFrameAnalyser with a fake face detector on generated images (no real faces)."""

from pathlib import Path

import cv2
import numpy as np

from app.adapters.vision.frame_analyser import OpenCvFrameAnalyser, background_histogram
from app.application.ports import FaceBox, Frame

TOP_RIGHT = FaceBox(x=0.85, y=0.05, w=0.08, h=0.12, score=0.9)
ELSEWHERE = FaceBox(x=0.10, y=0.60, w=0.08, h=0.12, score=0.9)


class ScriptedDetector:
    """Returns pre-set faces for each successive image."""

    def __init__(self, per_image: list[list[FaceBox]]) -> None:
        self._queue = list(per_image)

    def detect(self, image: object) -> list[FaceBox]:
        return self._queue.pop(0)


def _frames(tmp_path: Path, n: int, colour=(40, 120, 200)) -> tuple[Frame, ...]:
    frames = []
    for i in range(n):
        img = np.full((360, 640, 3), colour, np.uint8)
        img[18:61, 544:595] = 255  # a white "face" patch where TOP_RIGHT is
        path = tmp_path / f"{i:03d}.jpg"
        cv2.imwrite(str(path), img)
        frames.append(Frame(i * 30.0, path))
    return tuple(frames)


def test_teacher_tile_is_the_most_frequent_face_position(tmp_path):
    faces = [[TOP_RIGHT], [TOP_RIGHT, ELSEWHERE], [ELSEWHERE], [TOP_RIGHT], []]
    m = OpenCvFrameAnalyser(ScriptedDetector(faces), reference=None).analyse(_frames(tmp_path, 5))
    assert m.teacher_tile_found
    assert [o.teacher_face for o in m.observations] == [True, True, False, True, False]
    assert m.face_visible_ratio == 0.6


def test_no_faces_at_all_means_no_tile(tmp_path):
    m = OpenCvFrameAnalyser(ScriptedDetector([[], []]), reference=None).analyse(_frames(tmp_path, 2))
    assert not m.teacher_tile_found and m.face_visible_ratio == 0.0


def test_brightness_and_background_similarity(tmp_path):
    frames = _frames(tmp_path, 12)
    image = cv2.imread(str(frames[0].path))
    reference = background_histogram(image, TOP_RIGHT)  # the same background -> similarity ~1
    m = OpenCvFrameAnalyser(ScriptedDetector([[TOP_RIGHT]] * 12), reference).analyse(frames)
    assert m.face_brightness_median > 200  # white patch
    assert m.background_similarity_median > 0.99


def test_background_histogram_sums_to_one(tmp_path):
    image = cv2.imread(str(_frames(tmp_path, 1)[0].path))
    assert abs(float(background_histogram(image, TOP_RIGHT).sum()) - 1.0) < 1e-4
