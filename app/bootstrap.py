"""Composition root: the only place that knows which adapter implements which port."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

from app.adapters.audio.audio_analyser import NumpyAudioAnalyser
from app.adapters.llm.judge import LlmCriterionJudge
from app.adapters.media.ffmpeg_extractor import FfmpegMediaExtractor
from app.adapters.media.link_downloader import LinkDownloader
from app.adapters.text.wordfreq_vocabulary import WordfreqVocabulary
from app.adapters.transcript.vtt_reader import VttTranscriptReader
from app.adapters.vision.frame_analyser import OpenCvFrameAnalyser, load_reference
from app.adapters.vision.yunet_face_detector import YuNetFaceDetector
from app.adapters.workspace import TempWorkspace
from app.application.assess_recording import AssessRecording
from app.application.ports import (
    AudioAnalyser,
    CriterionJudge,
    FrameAnalyser,
    LLMClient,
    MediaExtractor,
    Transcriber,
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


def build_strict_vocabulary(settings: Settings) -> Vocabulary:
    """Very common words only, for capitalised words in a name position (D5 hardening, B12)."""
    return WordfreqVocabulary(min_zipf=settings.vocab_name_position_min_zipf)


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


def _anthropic_client(settings: Settings) -> LLMClient:
    from app.adapters.llm.anthropic_client import AnthropicJsonClient  # imported only when used

    return AnthropicJsonClient(settings.llm_api_key, settings.llm_model, settings.llm_effort,
                               settings.llm_max_tokens)


# Adding a provider (D15): write one adapter with `complete_json(system, user, schema) -> dict`,
# register it here, and set CLASS_REVIEW_LLM_PROVIDER / _LLM_MODEL. Nothing else changes.
LLM_PROVIDERS: dict[str, Callable[[Settings], LLMClient]] = {
    "anthropic": _anthropic_client,
}


def build_llm_client(settings: Settings) -> LLMClient | None:
    """None when no API key is configured: the LLM criteria then become "not assessable"."""
    if not settings.llm_api_key:
        return None
    try:
        factory = LLM_PROVIDERS[settings.llm_provider]
    except KeyError:
        known = sorted(LLM_PROVIDERS)
        raise ValueError(f"unknown LLM provider {settings.llm_provider!r}; known: {known}") from None
    return factory(settings)


def build_criterion_judge(settings: Settings) -> CriterionJudge | None:
    client = build_llm_client(settings)
    return LlmCriterionJudge(client) if client is not None else None


def build_assess_recording(
    settings: Settings, use_llm: bool = True, judge: CriterionJudge | None = None
) -> AssessRecording:
    """The whole pipeline, wired. Also removes run folders left behind by an earlier crash.

    `judge` overrides the configured LLM judge (used by scripts/calibrate.py to count tokens).
    """
    workspace = build_workspace(settings)
    workspace.sweep_stale(settings.workspace_max_age_hours)
    return AssessRecording(
        workspace=workspace,
        extractor=build_media_extractor(settings),
        transcript_reader=build_transcript_reader(),
        vocabulary=build_vocabulary(settings),
        strict_vocabulary=build_strict_vocabulary(settings),
        lexicon=build_english_lexicon(settings),
        language_thresholds=build_language_thresholds(settings),
        frame_analyser=build_frame_analyser(settings),
        audio_analyser=build_audio_analyser(settings),
        judge=judge if judge is not None else (build_criterion_judge(settings) if use_llm else None),
        teacher_silence_min_seconds=settings.teacher_silence_min_seconds,
        transcriber=build_transcriber(settings),
    )


def build_transcriber(settings: Settings) -> Transcriber | None:
    """Local speech recognition (D7); None when switched off (no .vtt -> content not assessable)."""
    if not settings.whisper_model:
        return None
    from app.adapters.transcript.whisper_transcriber import WhisperTranscriber  # heavy, only when used

    return WhisperTranscriber(settings.whisper_model, settings.whisper_threads)


def build_link_downloader(settings: Settings) -> LinkDownloader:
    return LinkDownloader(max_bytes=settings.link_max_mb * 1024 * 1024)


def build_workspace(settings: Settings) -> TempWorkspace:
    """Returns the concrete type: callers also need sweep_stale() at start-up."""
    return TempWorkspace(Path(settings.workspace_dir) if settings.workspace_dir else None)
