"""All settings. The only module that reads environment variables (ENGINEERING.md)."""

from __future__ import annotations

import os
from collections.abc import Mapping
from dataclasses import dataclass

_PREFIX = "CLASS_REVIEW_"


@dataclass(frozen=True)
class Settings:
    # Anonymiser (D5): minimum wordfreq Zipf frequency for a capitalised word to be kept.
    vocab_min_zipf: float = 3.5

    @classmethod
    def from_env(cls, env: Mapping[str, str] | None = None) -> Settings:
        env = os.environ if env is None else env
        return cls(vocab_min_zipf=float(env.get(f"{_PREFIX}VOCAB_MIN_ZIPF", cls.vocab_min_zipf)))
