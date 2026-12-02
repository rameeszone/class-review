"""The provider-neutral judge with a fake LLM client: no network, no cost. Made-up names only."""

from app.adapters.llm.judge import LLM_CRITERIA, SCHEMA, LlmCriterionJudge
from app.application.ports import LLMError
from app.domain.anonymise import anonymise
from app.domain.language import LanguageBand, LanguageReport, LanguageThresholds
from app.domain.models import Segment, Transcript, TranscriptSource
from app.domain.rubric import CriterionStatus
from app.domain.teacher import assign_roles
from app.domain.transcript_metrics import compute_transcript_metrics


class FakeVocabulary:
    def is_common(self, word: str) -> bool:
        return word.lower() not in {"ilvana", "morrick", "kiaan", "dorsel"}


class FakeClient:
    def __init__(self, reply=None, error=None):
        self.reply, self.error, self.calls = reply, error, []

    def complete_json(self, system, user, schema):
        self.calls.append((system, user, schema))
        if self.error:
            raise self.error
        return self.reply


def _inputs(band=LanguageBand.HIGH):
    raw = Transcript((
        Segment(60, 64, "Ilvana Morrick", "Good evening Kiaan, how was your day?"),
        Segment(65, 67, "Kiaan Dorsel", "It was good, we played chess!"),
        Segment(2500, 2505, "Ilvana Morrick",
                "For homework, please solve the five puzzles in the worksheet."),
    ), TranscriptSource.VTT)
    anon = anonymise(raw, assign_roles(raw), FakeVocabulary())
    language = LanguageReport(1.0, 20, band, (), LanguageThresholds(0.975, 0.9))
    return anon, compute_transcript_metrics(anon, 2700), language


def _item(cid, score, evidence=(), reason="r"):
    return {"id": cid, "score": score, "reason": reason, "evidence": list(evidence)}


def test_prompt_contains_only_anonymised_text():
    client = FakeClient({"criteria": []})
    LlmCriterionJudge(client).judge(*_inputs())
    system, user, schema = client.calls[0]
    assert "Ilvana" not in user and "Kiaan" not in user and "Morrick" not in user
    assert "[1:00] Teacher: Good evening S1, how was your day?" in user
    assert schema is SCHEMA and "C1 Introduction and rapport" in user


def test_verified_quotes_kept_with_real_timestamps_and_invented_ones_dropped():
    reply = {"criteria": [
        _item("C1", 5, [
            {"time": "1:30", "quote": "Good evening S1, how was your day?", "note": "Warm start"},
            {"time": "1:00", "quote": "Welcome everyone to a wonderful class", "note": "invented"},
        ]),
        _item("C4", 5, [{"time": "41:40", "quote": "please solve the five puzzles in the worksheet",
                         "note": "Clear homework"}]),
    ]}
    judge = LlmCriterionJudge(FakeClient(reply))
    results = {r.criterion: r for r in judge.judge(*_inputs())}
    c1 = results["C1"]
    assert c1.score == 5 and len(c1.observations) == 1
    assert c1.observations[0].timestamp == 60 and c1.observations[0].text.startswith("Warm start")
    assert results["C4"].observations[0].timestamp == 2500
    assert judge.last_dropped_quotes == 1


def test_absence_notes_score_zero_and_missing_criteria():
    reply = {"criteria": [
        _item("C5", 1, [{"time": "", "quote": "", "note": "The class ends without a recap or goodbye."}]),
        _item("C2", 0, reason="No new student joined."),
    ]}
    results = {r.criterion: r for r in LlmCriterionJudge(FakeClient(reply)).judge(*_inputs())}
    assert results["C5"].score == 1 and results["C5"].observations[0].timestamp is None
    assert results["C2"].status is CriterionStatus.NOT_ASSESSABLE
    assert results["C2"].reason == "No new student joined."
    assert results["C3"].status is CriterionStatus.NOT_ASSESSABLE
    assert [r.criterion for r in LlmCriterionJudge(FakeClient(reply)).judge(*_inputs())] == list(LLM_CRITERIA)


def test_llm_failure_makes_criteria_not_assessable_instead_of_crashing():
    results = LlmCriterionJudge(FakeClient(error=LLMError("the LLM declined"))).judge(*_inputs())
    assert all(r.status is CriterionStatus.NOT_ASSESSABLE for r in results)
    assert "declined" in results[0].reason


def test_garbage_output_is_handled():
    results = LlmCriterionJudge(FakeClient(["not", "a", "dict"])).judge(*_inputs())
    assert all(r.status is CriterionStatus.NOT_ASSESSABLE for r in results)


def test_non_english_transcript_is_not_sent():
    client = FakeClient({"criteria": []})
    results = LlmCriterionJudge(client).judge(*_inputs(LanguageBand.LOW))
    assert client.calls == [] and all(r.status is CriterionStatus.NOT_ASSESSABLE for r in results)


def test_prompt_explains_unknown_speakers_for_local_transcripts():
    raw = Transcript((Segment(5, 9, None, "Hello everyone, today we learn the fork."),), TranscriptSource.ASR)
    anon = anonymise(raw, {}, FakeVocabulary())
    language = LanguageReport(1.0, 7, LanguageBand.HIGH, (), LanguageThresholds(0.975, 0.9))
    client = FakeClient({"criteria": []})
    LlmCriterionJudge(client).judge(anon, compute_transcript_metrics(anon, 600), language)
    user = client.calls[0][1]
    assert "WITHOUT speaker names" in user and "[0:05] Unknown: Hello everyone" in user
    assert "students the teacher addressed" not in user
