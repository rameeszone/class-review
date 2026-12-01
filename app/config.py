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
