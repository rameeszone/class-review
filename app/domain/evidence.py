"""Check the LLM's evidence against the transcript (anti-hallucination). Pure domain rule.

An LLM can misquote or invent a timestamp. Every quote it cites must actually appear in the anonymised
transcript near the time it gives; the returned timestamp is the real start of that utterance.
Quotes that cannot be found are dropped, so every observation shown to the user is verifiable.
"""

from __future__ import annotations

import re

from app.domain.models import AnonymisedTranscript

_NON_WORD = re.compile(r"[^\w\[\]]+")


def normalise(text: str) -> str:
    return _NON_WORD.sub(" ", text.lower()).strip()


def parse_clock(text: str) -> float | None:
    """'m:ss' or 'h:mm:ss' -> seconds; None if it is not a time."""
    parts = text.strip().split(":")
    if not 2 <= len(parts) <= 3 or not all(p.isdigit() for p in parts):
        return None
    seconds = 0
    for p in parts:
        seconds = seconds * 60 + int(p)
    return float(seconds)


def locate_quote(
    transcript: AnonymisedTranscript, quote: str, near: float | None, window: float = 120.0
) -> float | None:
    """Start time of the utterance containing `quote` within `window` s of `near`; None if not found.

    With `near` None, the whole transcript is searched (closest match is not defined, first wins).
    Short quotes (fewer than 3 words) are rejected: they would match almost anywhere.
    """
    wanted = normalise(quote)
    if len(wanted.split()) < 3:
        return None
    segments = transcript.segments
    candidates = [s for s in segments if near is None or abs(s.start - near) <= window]
    for i, seg in enumerate(candidates):
        # allow a quote to run over into the next utterance by the same speaker
        joined = seg.text
        if i + 1 < len(candidates) and candidates[i + 1].role == seg.role:
            joined += " " + candidates[i + 1].text
        if wanted in normalise(joined):
            return seg.start
    return None
