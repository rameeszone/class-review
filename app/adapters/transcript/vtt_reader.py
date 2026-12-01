"""Zoom WebVTT transcript reader (implements ports.TranscriptReader)."""

from __future__ import annotations

import re
from pathlib import Path

from app.domain.models import Segment, Transcript, TranscriptSource

_TIMING = re.compile(
    r"^(?:(\d+):)?(\d{1,2}):(\d{2})[.,](\d{3})\s*-->\s*(?:(\d+):)?(\d{1,2}):(\d{2})[.,](\d{3})"
)
_MAX_SPEAKER_LEN = 60


def _seconds(h: str | None, m: str, s: str, ms: str) -> float:
    return int(h or 0) * 3600 + int(m) * 60 + int(s) + int(ms) / 1000


def _split_speaker(text: str) -> tuple[str | None, str]:
    """Zoom writes 'Display Name: words'. Anything else has no speaker."""
    speaker, sep, rest = text.partition(": ")
    if sep and 0 < len(speaker.strip()) <= _MAX_SPEAKER_LEN:
        return speaker.strip(), rest.strip()
    return None, text.strip()


def parse_vtt(content: str) -> Transcript:
    segments: list[Segment] = []
    timing: tuple[float, float] | None = None
    lines: list[str] = []

    def flush() -> None:
        if timing and lines:
            speaker, text = _split_speaker(" ".join(lines))
            if text:
                segments.append(Segment(timing[0], timing[1], speaker, text))

    for raw in content.lstrip("﻿").splitlines():
        line = raw.strip()
        match = _TIMING.match(line)
        if match:
            flush()
            g = match.groups()
            timing, lines = (_seconds(*g[:4]), _seconds(*g[4:])), []
        elif not line:
            flush()
            timing, lines = None, []
        elif timing is not None:
            lines.append(line)
    flush()
    return Transcript(segments=tuple(segments), source=TranscriptSource.VTT)


class VttTranscriptReader:
    def read(self, path: Path) -> Transcript:
        return parse_vtt(path.read_text(encoding="utf-8", errors="replace"))
