"""Composition root: the only place that knows which adapter implements which port."""

from __future__ import annotations

from pathlib import Path

from app.adapters.audio.audio_analyser import NumpyAudioAnalyser
from app.adapters.media.ffmpeg_extractor import FfmpegMediaExtractor
from app.adapters.text.wordfreq_vocabulary import WordfreqVocabulary
from app.adapters.transcript.vtt_reader import VttTranscriptReader
from app.adapters.vision.frame_analyser import OpenCvFrameAnalyser, load_reference
from app.adapters.vision.yunet_face_detector import YuNetFaceDetector
from app.adapters.workspace import TempWorkspace
from app.application.ports import (
    AudioAnalyser,
    FrameAnalyser,
    MediaExtractor,
    TranscriptReader,
    Vocabulary,
)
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


def build_media_extractor(settings: Settings) -> MediaExtractor:
    return FfmpegMediaExtractor(
        frame_interval=settings.frame_interval_seconds,
        frame_width=settings.frame_width,
        timeout_seconds=settings.ffmpeg_timeout_seconds,
    )


def build_frame_analyser(settings: Settings) -> FrameAnalyser:
    detector = YuNetFaceDetector(Path(settings.yunet_model_path))
    return OpenCvFrameAnalyser(detector, load_reference(Path(settings.background_reference_path)))


def build_audio_analyser(settings: Settings) -> AudioAnalyser:
    return NumpyAudioAnalyser(silence_db=settings.audio_silence_db)


def build_workspace(settings: Settings) -> TempWorkspace:
    """Returns the concrete type: callers also need sweep_stale() at start-up."""
    return TempWorkspace(Path(settings.workspace_dir) if settings.workspace_dir else None)
