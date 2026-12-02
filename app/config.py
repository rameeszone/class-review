"""All settings. The only module that reads environment variables (ENGINEERING.md)."""

from __future__ import annotations

import os
from collections.abc import Mapping
from dataclasses import dataclass, fields

_PREFIX = "CLASS_REVIEW_"


@dataclass(frozen=True)
class Settings:
    # Anonymiser (D5): minimum wordfreq Zipf frequency for a capitalised word to be kept.
    vocab_min_zipf: float = 3.5
    # Language check (D6): a word counts as English at this Zipf frequency or above. Measured in B4:
    # Zoom's ASR writes Malayalam as *real* English words, so a loose cut-off (1.0) cannot tell them apart
    # (Malayalam demo 0.915 vs English 0.99+); at 3.5 the gap is clear.
    language_min_zipf: float = 3.5
    # English coverage bands (D6): >= high -> HIGH, < low -> LOW, else MEDIUM. Set from the 12 samples
    # (B4): English classes 0.988 to 0.996, code-switched class 0.964, Malayalam demo 0.826.
    language_high: float = 0.975
    language_low: float = 0.90
    # Media extraction (B5): one frame every N seconds, scaled to this width (validated in step 1).
    frame_interval_seconds: float = 30.0
    frame_width: int = 640
    ffmpeg_timeout_seconds: int = 1800
    # Per-run temp folders (data rule): base folder ("" = system temp), and the age after which a
    # folder left behind by a crash is deleted.
    workspace_dir: str = ""
    workspace_max_age_hours: float = 6.0
    # Vision (B6): YuNet model (fetched by scripts/fetch_models.sh) and the background reference
    # (colour-histogram numbers only, built by scripts/build_background_reference.py).
    yunet_model_path: str = "models/face_detection_yunet_2023mar.onnx"
    background_reference_path: str = "app/adapters/vision/background_reference.json"
    # Audio and transcript signals (B7): a second quieter than this counts as silence; a teacher-silent
    # stretch this long (seconds) is reported (criterion 11).
    audio_silence_db: float = -45.0
    teacher_silence_min_seconds: float = 180.0

    @classmethod
    def from_env(cls, env: Mapping[str, str] | None = None) -> Settings:
        """Read CLASS_REVIEW_<FIELD_NAME_UPPERCASE> for each field; missing ones keep their default."""
        env = os.environ if env is None else env
        values = {}
        for f in fields(cls):
            raw = env.get(f"{_PREFIX}{f.name.upper()}")
            if raw is not None:
                values[f.name] = type(f.default)(raw)
        return cls(**values)
