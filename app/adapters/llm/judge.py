"""LLM judge for the spoken-content criteria (implements ports.CriterionJudge). Provider-neutral (D15).

Builds the prompt from the anonymised transcript and measured facts, asks any LLMClient for JSON
against a fixed schema, then checks every quote against the transcript (domain.evidence): quotes that
cannot be found are dropped, so each observation shown is verifiable. Failures never crash a run:
the affected criteria become "not assessable" with the reason.
"""

from __future__ import annotations

from pathlib import Path

from app.application.ports import LLMClient, LLMError
from app.domain.evidence import locate_quote, parse_clock
from app.domain.language import LanguageBand, LanguageReport
from app.domain.metrics import TranscriptMetrics
from app.domain.models import AnonymisedTranscript, RoleKind
from app.domain.rubric import CriterionResult, Observation, assessed, clock, not_assessable

LLM_CRITERIA = ("C1", "C2", "C3", "C4", "C5", "C6")
_PROMPTS = Path(__file__).parent / "prompts"
MAX_EVIDENCE = 3

SCHEMA: dict = {
    "type": "object",
    "properties": {
        "criteria": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "id": {"type": "string", "enum": list(LLM_CRITERIA)},
                    "score": {"type": "integer", "enum": [0, 1, 2, 3, 4, 5]},
                    "reason": {"type": "string"},
                    "evidence": {
                        "type": "array",
                        "items": {
                            "type": "object",
                            "properties": {
                                "time": {"type": "string"},
                                "quote": {"type": "string"},
                                "note": {"type": "string"},
                            },
                            "required": ["time", "quote", "note"],
                            "additionalProperties": False,
                        },
                    },
                },
                "required": ["id", "score", "reason", "evidence"],
                "additionalProperties": False,
            },
        }
    },
    "required": ["criteria"],
    "additionalProperties": False,
}


def render_transcript(transcript: AnonymisedTranscript) -> str:
    return "\n".join(f"[{clock(s.start)}] {s.role.label}: {s.text}" for s in transcript.segments)


def build_user_prompt(
    transcript: AnonymisedTranscript, facts: TranscriptMetrics, language: LanguageReport
) -> str:
    lines = [
        (_PROMPTS / "rubric.md").read_text(encoding="utf-8").strip(),
        "",
        "Measured facts (from the transcript, for context):",
    ]
    if all(s.role.kind is RoleKind.UNKNOWN for s in transcript.segments):
        lines += [
            f"- Recording length: {facts.duration / 60:.0f} min.",
            "- This transcript was made by local speech recognition WITHOUT speaker names: every line is "
            "labelled 'Unknown'. Work out from the content which lines are the teacher's. Students' names "
            "may be masked as [NAME].",
        ]
    else:
        lines += [
            f"- Recording length: {facts.duration / 60:.0f} min; students who spoke: "
            f"{facts.students_speaking}; students the teacher addressed by name: {facts.students_addressed} "
            f"({facts.student_mentions} times).",
            f"- Teacher's share of the words: {facts.teacher_talk_share:.0%}; teacher questions per minute: "
            f"{facts.teacher_questions_per_minute:.1f}.",
        ]
    if language.band is LanguageBand.MEDIUM:
        spans = ", ".join(f"{clock(w.start)}-{clock(w.end)}" for w in language.unreliable_windows)
        spans = spans or "some parts"
        lines.append(f"- Parts of the transcript are not readable English ({spans}); judge from the rest.")
    lines += [
        "",
        "Judge criteria C1 to C6 and return them in the required JSON format.",
        "",
        "Transcript:",
        render_transcript(transcript),
    ]
    return "\n".join(lines)


class LlmCriterionJudge:
    def __init__(self, client: LLMClient) -> None:
        self._client = client
        self.last_dropped_quotes = 0  # for logging/calibration: evidence the transcript did not support

    def judge(
        self, transcript: AnonymisedTranscript, facts: TranscriptMetrics, language: LanguageReport
    ) -> tuple[CriterionResult, ...]:
        self.last_dropped_quotes = 0
        if language.band is LanguageBand.LOW:
            return _all_not_assessable("Most of the transcript is not readable English (D6).")
        if not transcript.segments:
            return _all_not_assessable("The transcript is empty.")
        try:
            data = self._client.complete_json(
                (_PROMPTS / "system.md").read_text(encoding="utf-8"),
                build_user_prompt(transcript, facts, language),
                SCHEMA,
            )
        except LLMError as err:
            return _all_not_assessable(f"The language model could not judge this class ({err}).")
        return self._to_results(data, transcript)

    def _to_results(self, data: dict, transcript: AnonymisedTranscript) -> tuple[CriterionResult, ...]:
        by_id = {}
        for item in data.get("criteria", []) if isinstance(data, dict) else []:
            if isinstance(item, dict) and item.get("id") in LLM_CRITERIA and item["id"] not in by_id:
                by_id[item["id"]] = item

        results = []
        for cid in LLM_CRITERIA:
            item = by_id.get(cid)
            if item is None:
                results.append(not_assessable(cid, "The language model returned no judgement."))
                continue
            score, reason = item.get("score"), str(item.get("reason", "")).strip()
            if score not in (1, 2, 3, 4, 5):
                results.append(not_assessable(cid, reason or "Not assessable from the transcript."))
                continue
            observations = self._verified(item.get("evidence", []), transcript)
            if not observations and reason:
                observations = [Observation(reason)]
            results.append(assessed(cid, score, *observations))
        return tuple(results)

    def _verified(self, evidence: list, transcript: AnonymisedTranscript) -> list[Observation]:
        kept: list[Observation] = []
        for ev in evidence if isinstance(evidence, list) else []:
            if not isinstance(ev, dict) or len(kept) >= MAX_EVIDENCE:
                continue
            quote, note = str(ev.get("quote", "")).strip(), str(ev.get("note", "")).strip()
            if not quote:  # evidence of absence: a note without a line to cite
                if note:
                    kept.append(Observation(note))
                continue
            at = locate_quote(transcript, quote, parse_clock(str(ev.get("time", ""))))
            if at is None:
                self.last_dropped_quotes += 1
                continue
            kept.append(Observation(f'{note} ("{quote}")' if note else f'"{quote}"', at))
        return kept


def _all_not_assessable(reason: str) -> tuple[CriterionResult, ...]:
    return tuple(not_assessable(cid, reason) for cid in LLM_CRITERIA)
