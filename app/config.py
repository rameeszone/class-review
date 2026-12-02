"""All settings. The only module that reads environment variables (ENGINEERING.md).

Values come from the environment; locally, a git-ignored `.env` file in the working directory fills in
anything not set there (real environment variables always win). Secrets are never shown in repr().
"""

from __future__ import annotations

import os
from collections.abc import Mapping
from dataclasses import dataclass, field, fields
from pathlib import Path

_PREFIX = "CLASS_REVIEW_"


@dataclass(frozen=True)
class Settings:
    # Anonymiser (D5): minimum wordfreq Zipf frequency for a capitalised word to be kept.
    vocab_min_zipf: float = 3.5
    # ... and where a capitalised word is most likely a name (mid-sentence, or "Name, ..." at the start),
    # it is kept only if very common (B12: a child's name, misheard as a common word, slipped through).
    vocab_name_position_min_zipf: float = 5.0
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
    # Recording from a link (B13): size limit, same as the upload limit (D11).
    link_max_mb: int = 500
    # Local transcription when no .vtt is uploaded (B12, D7/D18): a faster-whisper model name or a local
    # model folder ("" turns local transcription off); CPU threads (0 = all).
    whisper_model: str = "models/whisper-base"
    whisper_threads: int = 2  # = the server's vCPUs; 0 (auto) oversubscribes in a CPU-limited container
    # Vision (B6): YuNet model (fetched by scripts/fetch_models.sh) and the background reference
    # (colour-histogram numbers only, built by scripts/build_background_reference.py).
    yunet_model_path: str = "models/face_detection_yunet_2023mar.onnx"
    background_reference_path: str = "app/adapters/vision/background_reference.json"
    # Audio and transcript signals (B7): a second quieter than this counts as silence; a teacher-silent
    # stretch this long (seconds) is reported (criterion 11).
    audio_silence_db: float = -45.0
    teacher_silence_min_seconds: float = 180.0
    # LLM judge (B9, D15): provider name (see app/bootstrap.py), model, effort, output limit, API key.
    llm_provider: str = "anthropic"
    llm_model: str = "claude-opus-5-5"
    llm_effort: str = "high"
    llm_max_tokens: int = 16000
    llm_api_key: str = field(default="", repr=False)

    @classmethod
    def from_env(cls, env: Mapping[str, str] | None = None, dotenv: Path | None = Path(".env")) -> Settings:
        """Read CLASS_REVIEW_<FIELD_NAME_UPPERCASE> for each field; missing ones keep their default."""
        merged = {**_read_dotenv(dotenv), **(os.environ if env is None else env)}
        values = {}
        for f in fields(cls):
            raw = merged.get(f"{_PREFIX}{f.name.upper()}")
            if raw is not None:
                values[f.name] = type(f.default)(raw)
        return cls(**values)


def _read_dotenv(path: Path | None) -> dict[str, str]:
    """Minimal KEY=VALUE reader for a local .env (comments and blank lines ignored)."""
    if path is None or not path.is_file():
        return {}
    values = {}
    for line in path.read_text(encoding="utf-8-sig").splitlines():  # -sig: tolerate a Windows BOM
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            key, _, value = line.partition("=")
            values[key.strip()] = value.strip().strip('"').strip("'")
    return values
