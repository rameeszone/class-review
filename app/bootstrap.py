"""Composition root: the only place that knows which adapter implements which port."""

from __future__ import annotations

from app.adapters.text.wordfreq_vocabulary import WordfreqVocabulary
from app.adapters.transcript.vtt_reader import VttTranscriptReader
from app.application.ports import TranscriptReader, Vocabulary
from app.config import Settings


def build_transcript_reader() -> TranscriptReader:
    return VttTranscriptReader()


def build_vocabulary(settings: Settings) -> Vocabulary:
    return WordfreqVocabulary(min_zipf=settings.vocab_min_zipf)
