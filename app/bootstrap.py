"""Composition root: the only place that knows which adapter implements which port."""

from __future__ import annotations

from app.adapters.text.wordfreq_vocabulary import WordfreqVocabulary
from app.adapters.transcript.vtt_reader import VttTranscriptReader
from app.application.ports import TranscriptReader, Vocabulary
from app.config import Settings
from app.domain.language import LanguageThresholds


def build_transcript_reader() -> TranscriptReader:
    return VttTranscriptReader()


def build_vocabulary(settings: Settings) -> Vocabulary:
    """Common words, for the anonymiser (D5): strict, so rare words and names are masked."""
    return WordfreqVocabulary(min_zipf=settings.vocab_min_zipf)


def build_english_lexicon(settings: Settings) -> Vocabulary:
    """English words, for the language check (D6). Its own setting, so it can differ from the anonymiser's."""
    return WordfreqVocabulary(min_zipf=settings.language_min_zipf)


def build_language_thresholds(settings: Settings) -> LanguageThresholds:
    return LanguageThresholds(high=settings.language_high, low=settings.language_low)
