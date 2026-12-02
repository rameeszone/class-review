"""The main use case: assess one class recording (ARCHITECTURE.md section 5).

Depends only on ports and the domain; app/bootstrap.py supplies the adapters.
Fault tolerance: every step after extraction is guarded. A failed step makes only its own criteria
"not assessable" and is listed in `problems` (by error type only: no paths, no text). Only a
recording that cannot be read at all (MediaError) ends the run.
"""

from __future__ import annotations

import time
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol, TypeVar

from app.application.ports import (
    AudioAnalyser,
    CriterionJudge,
    ExtractedMedia,
    FrameAnalyser,
    MediaExtractor,
    Transcriber,
    TranscriptReader,
    Vocabulary,
    Workspace,
)
from app.domain.anonymise import anonymise
from app.domain.criteria.audio import combine_energy, voice_energy
from app.domain.criteria.info import talk_balance
from app.domain.criteria.presence import teacher_presence
from app.domain.criteria.sound import sound_and_connection
from app.domain.criteria.visual import background, face_visible, lighting
from app.domain.language import LanguageBand, LanguageReport, LanguageThresholds, assess_language
from app.domain.metrics import AudioMetrics, TranscriptMetrics, VisualMetrics
from app.domain.models import AnonymisedTranscript, RoleKind, Transcript, TranscriptSource
from app.domain.rating import Assessment, RatingPolicy, rate
from app.domain.rubric import RUBRIC, CriterionResult, not_assessable
from app.domain.teacher import assign_roles
from app.domain.transcript_metrics import compute_transcript_metrics

T = TypeVar("T")
LLM_IDS = ("C1", "C2", "C3", "C4", "C5")
TRANSCRIPT_RULE_IDS = ("C10", "C11", "C12")
VISUAL_IDS = ("C7", "C8", "C9")


class ProgressReporter(Protocol):
    def __call__(self, step: str, fraction: float) -> None: ...


@dataclass(frozen=True)
class AssessmentRequest:
    video_path: Path
    vtt_path: Path | None = None


@dataclass(frozen=True)
class RecordingFacts:
    duration: float
    has_video: bool
    has_audio: bool
    transcript_source: TranscriptSource | None  # None: no transcript at all
    language: LanguageReport | None
    llm_used: bool


@dataclass(frozen=True)
class AssessmentReport:
    assessment: Assessment
    facts: RecordingFacts
    problems: tuple[str, ...]
    timings: tuple[tuple[str, float], ...]  # (step, seconds)


class AssessRecording:
    def __init__(
        self,
        *,
        workspace: Workspace,
        extractor: MediaExtractor,
        transcript_reader: TranscriptReader,
        vocabulary: Vocabulary,
        lexicon: Vocabulary,
        language_thresholds: LanguageThresholds,
        frame_analyser: FrameAnalyser,
        audio_analyser: AudioAnalyser,
        judge: CriterionJudge | None,
        policy: RatingPolicy | None = None,
        teacher_silence_min_seconds: float = 180.0,
        transcriber: Transcriber | None = None,
        strict_vocabulary: Vocabulary | None = None,
    ) -> None:
        self._transcriber = transcriber
        self._strict = strict_vocabulary
        self._workspace = workspace
        self._extractor = extractor
        self._reader = transcript_reader
        self._vocabulary = vocabulary
        self._lexicon = lexicon
        self._thresholds = language_thresholds
        self._frames = frame_analyser
        self._audio = audio_analyser
        self._judge = judge
        self._policy = policy or RatingPolicy()
        self._min_silence = teacher_silence_min_seconds

    def run(self, request: AssessmentRequest, progress: ProgressReporter | None = None) -> AssessmentReport:
        run = _Run(progress)
        with self._workspace.run_folder() as folder:
            media: ExtractedMedia = run.step("Extracting audio and frames", 0.30,
                                             lambda: self._extractor.extract(request.video_path, folder))
            run.problems.extend(media.problems)

            raw = self._read_transcript(request, media, run)
            anon: AnonymisedTranscript | None = None
            language: LanguageReport | None = None
            facts_t: TranscriptMetrics | None = None
            if raw is not None:
                anon = run.guarded("Anonymising the transcript", 0.40,
                                   lambda: anonymise(raw, assign_roles(raw), self._vocabulary, self._strict))
            if anon is not None:
                language = run.guarded("Checking the transcript language", 0.45,
                                       lambda: assess_language(anon, self._lexicon, self._thresholds))
                facts_t = run.guarded(
                    "Measuring the transcript", 0.50,
                    lambda: compute_transcript_metrics(anon, media.duration, self._min_silence))

            visual: VisualMetrics | None = None
            if media.frames:
                visual = run.guarded("Analysing the video frames", 0.65,
                                     lambda: self._frames.analyse(media.frames))
            audio: AudioMetrics | None = None
            if media.audio_path is not None:
                spans = tuple((s.start, s.end) for s in anon.segments
                              if s.role.kind is RoleKind.TEACHER) if anon is not None else ()
                audio = run.guarded("Analysing the audio", 0.75,
                                    lambda: self._audio.analyse(media.audio_path, spans))

            judged = self._judge_content(anon, facts_t, language, run)

        results = self._criteria(media, visual, audio, facts_t, raw, judged)
        assessment = run.step("Rating", 1.0, lambda: rate(
            results, self._policy,
            language.band if language is not None else LanguageBand.HIGH,
            raw.source if raw is not None else TranscriptSource.VTT,
        ))
        facts = RecordingFacts(
            duration=media.duration,
            has_video=media.has_video,
            has_audio=media.has_audio,
            transcript_source=raw.source if raw is not None else None,
            language=language,
            llm_used=any(r.criterion in LLM_IDS and r.score is not None for r in judged),
        )
        return AssessmentReport(assessment, facts, tuple(run.problems), tuple(run.timings))

    # ------------------------------------------------------------------ steps

    def _read_transcript(
        self, request: AssessmentRequest, media: ExtractedMedia, run: _Run
    ) -> Transcript | None:
        if request.vtt_path is not None:
            transcript = run.guarded("Reading the transcript", 0.35,
                                     lambda: self._reader.read(request.vtt_path))
        elif self._transcriber is not None and media.audio_path is not None:
            run.problems.append("No transcript (.vtt) was uploaded: the audio was transcribed on this server "
                                "(less accurate, no speaker names), so teacher presence and talk share "
                                "could not be assessed.")
            transcript = run.guarded("Transcribing the audio (this takes a few minutes)", 0.55,
                                     lambda: self._transcriber.transcribe(media.audio_path))
        else:
            run.problems.append("No transcript (.vtt) was uploaded, so the spoken-content criteria "
                                "could not be assessed.")
            return None
        if transcript is not None and not transcript.segments:
            run.problems.append("The transcript file has no readable lines.")
            return None
        return transcript

    def _judge_content(self, anon, facts_t, language, run: _Run) -> tuple[CriterionResult, ...]:
        if anon is None or facts_t is None or language is None:
            return tuple(not_assessable(c, "No usable transcript.") for c in (*LLM_IDS, "C6"))
        if self._judge is None:
            return tuple(not_assessable(c, "The language model is not configured (no API key).")
                         for c in (*LLM_IDS, "C6"))
        judged = run.guarded("Judging the teaching (language model)", 0.95,
                             lambda: self._judge.judge(anon, facts_t, language))
        judged = judged or tuple(not_assessable(c, "The language model step failed.")
                                 for c in (*LLM_IDS, "C6"))
        failure = next((r.reason for r in judged if r.reason.startswith("The language model")), None)
        if failure and not any(r.score is not None for r in judged if r.criterion in LLM_IDS):
            run.problems.append(f"{failure} The rating uses the measured criteria only.")
        return judged

    @staticmethod
    def _criteria(media, visual, audio, facts_t, raw, judged) -> tuple[CriterionResult, ...]:
        by_id: dict[str, CriterionResult] = {r.criterion: r for r in judged if r.criterion in LLM_IDS}
        tone = next((r for r in judged if r.criterion == "C6"), None)
        by_id["C6"] = combine_energy(voice_energy(audio), tone)

        if visual is not None:
            by_id.update({"C7": face_visible(visual), "C8": background(visual), "C9": lighting(visual)})
        else:
            reason = "The recording has no usable video." if not media.has_video else "Video analysis failed."
            by_id.update({c: not_assessable(c, reason) for c in VISUAL_IDS})

        if facts_t is not None:
            by_id.update({"C10": talk_balance(facts_t), "C11": teacher_presence(facts_t),
                          "C12": sound_and_connection(facts_t)})
        else:
            reason = "No usable transcript." if raw is None else "Transcript analysis failed."
            by_id.update({c: not_assessable(c, reason) for c in TRANSCRIPT_RULE_IDS})
        return tuple(by_id[c.id] for c in RUBRIC)


class _Run:
    """Progress, timings and non-fatal problems of one run."""

    def __init__(self, progress: ProgressReporter | None) -> None:
        self._progress = progress
        self.timings: list[tuple[str, float]] = []
        self.problems: list[str] = []

    def step(self, name: str, fraction_done: float, fn: Callable[[], T]) -> T:
        if self._progress:
            self._progress(name, max(0.0, fraction_done - 0.05))
        start = time.perf_counter()
        try:
            return fn()
        finally:
            self.timings.append((name, time.perf_counter() - start))
            if self._progress:
                self._progress(name, fraction_done)

    def guarded(self, name: str, fraction_done: float, fn: Callable[[], T]) -> T | None:
        try:
            return self.step(name, fraction_done, fn)
        except Exception as err:  # noqa: BLE001 - one failed step must not end the run
            self.problems.append(f"{name} failed ({type(err).__name__}); its criteria were not assessed.")
            return None
