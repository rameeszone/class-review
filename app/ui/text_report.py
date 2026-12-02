"""Plain-text rendering of an AssessmentReport (command line; screen-reader friendly: no colour)."""

from __future__ import annotations

from app.application.assess_recording import AssessmentReport
from app.domain.rubric import SPECS, CriterionStatus, clock


def render_text(report: AssessmentReport) -> str:
    a, f = report.assessment, report.facts
    out: list[str] = []
    rating = a.rating.value if a.rating else "Not rated (nothing could be assessed)"
    score = f" (score {a.score:.2f} of 5)" if a.score is not None else ""
    out.append(f"RATING: {rating}{score}")
    if a.gated:
        problems = "; ".join(a.technical_problems)
        out.append(f"Rated Poor because of serious technical problems: {problems}.")
    out.append(f"Confidence: {a.confidence.value}")
    out += [f"  - {r}" for r in a.confidence_reasons]
    source = f.transcript_source.value if f.transcript_source else "none"
    language = f.language.band.value if f.language else "not checked"
    out += [
        f"Recording: {f.duration / 60:.0f} min; video {'yes' if f.has_video else 'no'}, audio "
        f"{'yes' if f.has_audio else 'no'}; transcript: {source}; English coverage: {language}; "
        f"language model used: {'yes' if f.llm_used else 'no'}.",
        "",
    ]
    if a.strengths:
        out.append("STRONGEST POINTS")
        out += [f"  + {SPECS[k.criterion].name} ({k.score}/5): {_obs(k.observation)}" for k in a.strengths]
    if a.weaknesses:
        out.append("WEAKEST POINTS")
        out += [f"  - {SPECS[k.criterion].name} ({k.score}/5): {_obs(k.observation)}" for k in a.weaknesses]
    out += ["", "ALL CRITERIA"]
    for r in a.criteria:
        spec = SPECS[r.criterion]
        if r.status is CriterionStatus.ASSESSED:
            head = f"{r.score}/5"
        elif r.status is CriterionStatus.INFO:
            head = "information"
        else:
            head = "not assessable"
        out.append(f"{r.criterion} {spec.name} [{spec.kind.value}, {spec.source.value}]: {head}")
        out += [f"    {_obs(o)}" for o in r.observations]
        if r.reason:
            out.append(f"    Note: {r.reason}")
    if report.problems:
        out += ["", "PROBLEMS DURING ANALYSIS"] + [f"  - {p}" for p in report.problems]
    total = sum(s for _, s in report.timings)
    out += ["", f"Timings (total {total:.0f} s): " + "; ".join(f"{n} {s:.1f} s" for n, s in report.timings)]
    return "\n".join(out)


def _obs(o) -> str:
    return f"[{clock(o.timestamp)}] {o.text}" if o.timestamp is not None else o.text
