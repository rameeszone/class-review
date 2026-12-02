"""Local-only: build the background reference (criterion 8) from recordings known to use it.

Usage:  python scripts/build_background_reference.py VIDEO [VIDEO ...]
Pass the recordings whose reviewers noted the branded background. For each, the colour histogram of
the area around the teacher's face is averaged over the frames; the reference is the mean over the
recordings (each counts equally). Writes only numbers (no image, no person) to the reference JSON,
and prints a leave-one-out check: each recording vs. a reference built from the others.
"""

from __future__ import annotations

import json
import sys
from datetime import date
from pathlib import Path

import cv2
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.adapters.vision.frame_analyser import (  # noqa: E402
    HIST_BINS,
    background_histogram,
    find_teacher_tile,
    teacher_face,
)
from app.adapters.vision.yunet_face_detector import YuNetFaceDetector  # noqa: E402
from app.bootstrap import build_media_extractor, build_workspace  # noqa: E402
from app.config import Settings  # noqa: E402


def recording_histogram(
    video: Path, settings: Settings, detector: YuNetFaceDetector
) -> tuple[np.ndarray, int]:
    with build_workspace(settings).run_folder() as folder:
        media = build_media_extractor(settings).extract(video, folder)
        images = [cv2.imread(str(f.path)) for f in media.frames]
        faces = [detector.detect(img) if img is not None else [] for img in images]
        tile = find_teacher_tile(faces)
        hists = []
        for img, fs in zip(images, faces, strict=True):
            face = teacher_face(fs, tile)
            if img is not None and face is not None:
                hists.append(background_histogram(img, face))
    if not hists:
        raise SystemExit("a reference recording has no detectable teacher face")
    return np.mean(hists, axis=0).astype(np.float32), len(hists)


def main(videos: list[Path]) -> None:
    settings = Settings.from_env()
    detector = YuNetFaceDetector(Path(settings.yunet_model_path))
    per_recording = []
    for i, video in enumerate(videos, 1):
        hist, used = recording_histogram(video, settings, detector)
        per_recording.append(hist)
        print(f"recording {i}: {used} frames with the teacher's face")

    reference = np.mean(per_recording, axis=0).astype(np.float32)
    print("leave-one-out similarity (each recording vs. reference from the others):")
    for i, hist in enumerate(per_recording, 1):
        others = np.mean([h for j, h in enumerate(per_recording, 1) if j != i], axis=0).astype(np.float32)
        print(f"  recording {i}: {cv2.compareHist(hist, others, cv2.HISTCMP_CORREL):.3f}")

    out = Path(settings.background_reference_path)
    out.write_text(json.dumps({
        "description": "Hue/saturation histogram (sums to 1) of the area around the teacher's face, "
                       "averaged over sample recordings whose reviewers noted the branded background. "
                       "Numbers only: no image, no person.",
        "bins": list(HIST_BINS),
        "recordings": len(per_recording),
        "built": date.today().isoformat(),
        "histogram": [round(float(v), 6) for v in reference],
    }, indent=1) + "\n", encoding="utf-8")
    print(f"wrote {out} ({reference.size} values)")


if __name__ == "__main__":
    if len(sys.argv) < 3:
        raise SystemExit("usage: build_background_reference.py VIDEO VIDEO [...]")
    main([Path(p) for p in sys.argv[1:]])
