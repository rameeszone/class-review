"""The locked rubric (decision D4) as data, and the result type every criterion produces."""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum


class CriterionKind(Enum):
    SCORED = "scored"
    HINT = "hint"  # low weight, shown with its confidence
    INFO = "information"  # shown, never scored


class Source(Enum):
    LLM = "LLM on the anonymised transcript"
    RULES = "measured"
    MIXED = "measured + LLM"


@dataclass(frozen=True)
class CriterionSpec:
    id: str
    name: str
    kind: CriterionKind
    source: Source
    weight: float  # provisional; calibrated in B11


_S, _H, _I = CriterionKind.SCORED, CriterionKind.HINT, CriterionKind.INFO
RUBRIC: tuple[CriterionSpec, ...] = (
    CriterionSpec("C1", "Introduction and rapport before teaching", _S, Source.LLM, 2.0),
    CriterionSpec("C2", "Time for new joiners to introduce themselves", _S, Source.LLM, 1.0),
    CriterionSpec("C3", "Individual engagement (students called by name)", _S, Source.LLM, 2.0),
    CriterionSpec("C4", "Homework given", _S, Source.LLM, 1.5),
    CriterionSpec("C5", "Proper wrap-up", _S, Source.LLM, 1.5),
    CriterionSpec("C6", "Energetic, pleasant communication", _H, Source.MIXED, 0.75),
    CriterionSpec("C7", "Teacher's face visible", _S, Source.RULES, 1.5),
    CriterionSpec("C8", "8x8 branded background", _H, Source.RULES, 0.5),
    CriterionSpec("C9", "Lighting", _H, Source.RULES, 0.5),
    CriterionSpec("C10", "Teacher vs student talk", _I, Source.RULES, 0.0),
    CriterionSpec("C11", "Teacher present throughout", _S, Source.RULES, 1.5),
    CriterionSpec("C12", "Sound and connection", _S, Source.RULES, 1.5),
)
SPECS: dict[str, CriterionSpec] = {c.id: c for c in RUBRIC}


class CriterionStatus(Enum):
    ASSESSED = "assessed"
    NOT_ASSESSABLE = "not assessable"
    INFO = "information"


@dataclass(frozen=True)
class Observation:
    """A specific, evidenced statement; `timestamp` (seconds) when it refers to a moment."""

    text: str
    timestamp: float | None = None


@dataclass(frozen=True)
class CriterionResult:
    criterion: str  # "C1".."C12"
    status: CriterionStatus
    score: int | None = None  # 1 (poor) .. 5 (excellent) when ASSESSED
    observations: tuple[Observation, ...] = field(default_factory=tuple)
    reason: str = ""  # why it is not assessable, or a caveat

    def __post_init__(self) -> None:
        if self.criterion not in SPECS:
            raise ValueError(f"unknown criterion {self.criterion}")
        if (self.status is CriterionStatus.ASSESSED) != (self.score is not None):
            raise ValueError("a score is required exactly when the criterion is assessed")
        if self.score is not None and not 1 <= self.score <= 5:
            raise ValueError("score must be 1..5")


def assessed(criterion: str, score: int, *observations: Observation, reason: str = "") -> CriterionResult:
    # int(): measurements may arrive as numpy numbers; results must be plain ints (JSON, comparisons).
    plain = int(max(1, min(5, score)))
    return CriterionResult(criterion, CriterionStatus.ASSESSED, plain, observations, reason)


def not_assessable(criterion: str, reason: str) -> CriterionResult:
    return CriterionResult(criterion, CriterionStatus.NOT_ASSESSABLE, None, (), reason)


def information(criterion: str, *observations: Observation) -> CriterionResult:
    return CriterionResult(criterion, CriterionStatus.INFO, None, observations)


def score_from(
    value: float, cutoffs: tuple[float, float, float, float], higher_is_better: bool = True
) -> int:
    """Map a number to 1..5 with four ascending cut-offs (the value reaching cut-off k scores k + 1)."""
    if not higher_is_better:
        return 6 - score_from(value, cutoffs, True)
    return 1 + sum(value >= c for c in cutoffs)


def clock(seconds: float) -> str:
    """Timestamp as m:ss (or h:mm:ss)."""
    s = int(round(seconds))
    h, rest = divmod(s, 3600)
    m, s = divmod(rest, 60)
    return f"{h}:{m:02d}:{s:02d}" if h else f"{m}:{s:02d}"
