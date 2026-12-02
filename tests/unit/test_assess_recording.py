"""The AssessRecording use case with fake ports: no media, no network, no cost. Made-up names only."""

from contextlib import contextmanager
from pathlib import Path

import pytest

from app.application.assess_recording import AssessmentRequest, AssessRecording
from app.application.ports import ExtractedMedia, Frame, MediaError
from app.domain.language import LanguageThresholds
from app.domain.metrics import AudioMetrics, VisualMetrics
from app.domain.models import Segment, Transcript, TranscriptSource
from app.domain.rubric import RUBRIC, CriterionStatus, Observation, assessed
from app.ui.text_report import render_text


class AllCommon:
    def is_common(self, word: str) -> bool:
        return word.lower() not in {"ilvana", "kiaan"}


class FakeWorkspace:
    def __init__(self):
        self.opened = self.closed = 0

    @contextmanager
    def run_folder(self):
        self.opened += 1
        try:
            yield Path("unused")
        finally:
            self.closed += 1


class FakeExtractor:
    def __init__(self, error=None, video=True, audio=True):
        self.error, self.video, self.audio = error, video, audio

    def extract(self, video_path, out_dir):
        if self.error:
            raise self.error
        frames = (Frame(0.0, Path("f0")), Frame(30.0, Path("f1"))) if self.video else ()
        return ExtractedMedia(2700.0, self.audio, self.video, Path("a.wav") if self.audio else None, frames,
                              () if self.video else ("no video stream",))


class FakeReader:
    def read(self, path):
        return Transcript((
            Segment(10, 14, "Ilvana Teach", "Good evening Kiaan, how was your day?"),
            Segment(15, 17, "Kiaan Kid", "It was good, we played chess today with my father"),
            Segment(2600, 2605, "Ilvana Teach", "For homework, solve the five puzzles. Bye everyone!"),
        ), TranscriptSource.VTT)


class FakeFrames:
    def __init__(self, error=None):
        self.error = error

    def analyse(self, frames):
        if self.error:
            raise self.error
        return VisualMetrics(len(frames), True, 0.6, None, 100.0, 0.9, ())


class FakeAudio:
    def __init__(self):
        self.spans = None

    def analyse(self, audio_path, teacher_spans):
        self.spans = teacher_spans
        return AudioMetrics(2700, 0.2, None, -22.0, 5.0, 900, bool(teacher_spans))


class FakeJudge:
    def __init__(self):
        self.seen = None

    def judge(self, transcript, facts, language):
        self.seen = transcript
        content = tuple(assessed(c, 4, Observation(f"{c} evidence", 10.0))
                        for c in ("C1", "C2", "C3", "C4", "C5"))
        return (*content, assessed("C6", 5, Observation("warm tone")))


def _pipeline(**overrides):
    parts = {"workspace": FakeWorkspace(), "extractor": FakeExtractor(), "transcript_reader": FakeReader(),
             "vocabulary": AllCommon(), "lexicon": AllCommon(),
             "language_thresholds": LanguageThresholds(0.975, 0.9), "frame_analyser": FakeFrames(),
             "audio_analyser": FakeAudio(), "judge": FakeJudge()}
    parts.update(overrides)
    return AssessRecording(**parts), parts


def test_happy_path_assesses_all_criteria_in_rubric_order():
    pipeline, parts = _pipeline()
    steps = []
    report = pipeline.run(AssessmentRequest(Path("v.mp4"), Path("t.vtt")),
                          progress=lambda s, f: steps.append(f))
    a = report.assessment
    assert [r.criterion for r in a.criteria] == [c.id for c in RUBRIC]
    assert a.rating is not None and report.facts.llm_used and report.problems == ()
    c6 = next(r for r in a.criteria if r.criterion == "C6")
    assert c6.score == 5 and len(c6.observations) == 2  # tone + measured voice combined
    assert steps[-1] == 1.0 and steps == sorted(steps)
    assert parts["workspace"].closed == 1
    assert parts["audio_analyser"].spans == ((10, 14), (2600, 2605))  # teacher's speech only
    assert "Ilvana" not in " ".join(s.text for s in parts["judge"].seen.segments)
    assert "RATING:" in render_text(report)


def test_no_transcript_makes_transcript_criteria_not_assessable():
    pipeline, parts = _pipeline()
    report = pipeline.run(AssessmentRequest(Path("v.mp4"), None))
    status = {r.criterion: r.status for r in report.assessment.criteria}
    for c in ("C1", "C2", "C3", "C4", "C5", "C10", "C11", "C12"):
        assert status[c] is CriterionStatus.NOT_ASSESSABLE
    assert status["C7"] is CriterionStatus.ASSESSED and parts["judge"].seen is None
    assert any("No transcript" in p for p in report.problems)


def test_unreadable_recording_raises_and_still_cleans_up():
    workspace = FakeWorkspace()
    pipeline, _ = _pipeline(workspace=workspace, extractor=FakeExtractor(error=MediaError("unreadable")))
    with pytest.raises(MediaError):
        pipeline.run(AssessmentRequest(Path("v.mp4"), Path("t.vtt")))
    assert workspace.opened == workspace.closed == 1


def test_without_llm_key_the_content_criteria_say_so():
    pipeline, _ = _pipeline(judge=None)
    report = pipeline.run(AssessmentRequest(Path("v.mp4"), Path("t.vtt")))
    c1 = report.assessment.criteria[0]
    assert c1.status is CriterionStatus.NOT_ASSESSABLE and "not configured" in c1.reason
    assert not report.facts.llm_used


def test_a_failing_step_only_affects_its_own_criteria():
    pipeline, _ = _pipeline(frame_analyser=FakeFrames(error=RuntimeError("secret path C:/x")))
    report = pipeline.run(AssessmentRequest(Path("v.mp4"), Path("t.vtt")))
    status = {r.criterion: r.status for r in report.assessment.criteria}
    assert all(status[c] is CriterionStatus.NOT_ASSESSABLE for c in ("C7", "C8", "C9"))
    assert status["C1"] is CriterionStatus.ASSESSED
    assert any("RuntimeError" in p for p in report.problems)
    assert not any("secret path" in p for p in report.problems)  # no messages/paths leak


def test_audio_only_recording():
    pipeline, _ = _pipeline(extractor=FakeExtractor(video=False))
    report = pipeline.run(AssessmentRequest(Path("v.mp4"), Path("t.vtt")))
    c7 = report.assessment.criteria[6]
    assert c7.status is CriterionStatus.NOT_ASSESSABLE and "no usable video" in c7.reason
    assert "no video stream" in report.problems


class FakeTranscriber:
    """Local transcription stand-in: no speaker names (D18)."""

    def transcribe(self, audio_path):
        return Transcript((
            Segment(10, 14, None, "Good evening everyone, how was your day?"),
            Segment(15, 17, None, "It was good, we played chess today"),
            Segment(2600, 2605, None, "For homework, solve the five puzzles. Bye everyone!"),
        ), TranscriptSource.ASR)


def test_without_vtt_the_audio_is_transcribed_locally():
    judge = FakeJudge()
    pipeline, _ = _pipeline(judge=judge, transcriber=FakeTranscriber())
    report = pipeline.run(AssessmentRequest(Path("v.mp4"), None))
    status = {r.criterion: r for r in report.assessment.criteria}
    assert report.facts.transcript_source is TranscriptSource.ASR
    assert judge.seen is not None and all(s.role.label == "Unknown" for s in judge.seen.segments)
    assert status["C1"].status is CriterionStatus.ASSESSED
    assert status["C10"].status is CriterionStatus.NOT_ASSESSABLE
    assert "Speakers are unknown" in status["C10"].reason
    assert status["C11"].status is CriterionStatus.NOT_ASSESSABLE
    assert report.assessment.confidence.value in ("Medium", "Low")
    assert any("transcribed on this server" in p for p in report.problems)
    c6 = status["C6"]
    assert any("teacher not separated" in o.text for o in c6.observations)  # whole-recording loudness


class FailingJudge:
    """Like the real judge when the LLM call fails (e.g. out of credit)."""

    def judge(self, transcript, facts, language):
        from app.domain.rubric import not_assessable

        reason = ("The language model could not judge this class (the language model account has run out "
                  "of credit or reached its spending limit).")
        return tuple(not_assessable(c, reason) for c in ("C1", "C2", "C3", "C4", "C5", "C6"))


def test_llm_failure_is_listed_as_a_problem_and_the_rating_still_comes():
    pipeline, _ = _pipeline(judge=FailingJudge())
    report = pipeline.run(AssessmentRequest(Path("v.mp4"), Path("t.vtt")))
    assert report.assessment.rating is not None
    assert any("run out of credit" in p and "measured criteria only" in p for p in report.problems)
