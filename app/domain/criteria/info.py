"""Criterion 10 (information only): who talks, and countable engagement facts.

Talk share is not scored: on the samples the weak classes had the HIGHEST teacher share (D4).
"""

from __future__ import annotations

from app.domain.metrics import TranscriptMetrics
from app.domain.rubric import CriterionResult, Observation, information, not_assessable


def talk_balance(m: TranscriptMetrics) -> CriterionResult:
    if m.total_words == 0:
        return not_assessable("C10", "The transcript is empty.")
    if m.teacher_words == 0 and m.students_speaking == 0:
        return not_assessable("C10", "Speakers are unknown (no .vtt transcript uploaded), so the talk "
                                     "share cannot be measured.")
    return information(
        "C10",
        Observation(f"The teacher spoke {m.teacher_talk_share:.0%} of the words; students "
                    f"{1 - m.teacher_talk_share:.0%}."),
        Observation(f"{m.students_speaking} students spoke; the teacher addressed {m.students_addressed} "
                    f"of them by name ({m.student_mentions} times); "
                    f"{m.teacher_questions_per_minute:.1f} teacher questions per minute."),
    )
