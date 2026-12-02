"""Countable signals in the anonymised transcript (criteria 3, 10, 11, 12). Pure domain rule."""

from __future__ import annotations

import re

from app.domain.metrics import Span, TranscriptEvent, TranscriptMetrics
from app.domain.models import AnonymisedTranscript, RoleKind

# Someone cannot hear/see, or the audio/video is failing. Matched in anyone's speech: a teacher saying
# "I can't hear you" also reports a sound problem in the class.
_SOUND_PROBLEM = re.compile(
    r"\b(?:can'?t|cannot|can not|couldn'?t|not able to) (?:hear|see)\b"
    r"|\bnot (?:audible|clear|visible)\b"
    r"|\b(?:a (?:little|bit) )?louder\b|\bspeak up\b"
    r"|\b(?:voice|audio|sound|video|screen|net|network|internet) (?:is |was )?"
    r"(?:breaking|cutting|lagging|stuck|frozen|freezing|not (?:coming|working|clear|visible))\b"
    r"|\b(?:lagging|echo|disconnected|network (?:issue|problem))\b",
    re.IGNORECASE,
)
# The teacher's routine checks at the start: not problems.
_SOUND_CHECK = re.compile(
    r"\bcan you (?:all )?(?:hear|see) (?:me|my)\b|\bam i (?:audible|visible)\b"
    r"|\bis my (?:voice|screen|audio) (?:clear|visible|audible)\b",
    re.IGNORECASE,
)
# For the teacher's own lines only hearing/connection counts: "I can't see you" is about a student's
# camera, not about the class's sound (found on the samples in B8).
_TEACHER_SOUND_PROBLEM = re.compile(
    r"\bhear\b|\baudible\b|\b(?:voice|audio|sound|net|network|internet) (?:is |was )?"
    r"(?:breaking|cutting|lagging|stuck|frozen|freezing|not)\b|\blagging\b|\becho\b|\bdisconnected\b",
    re.IGNORECASE,
)
_STUDENT_ROLE = re.compile(r"\bS(\d+)\b")


def compute_transcript_metrics(
    transcript: AnonymisedTranscript,
    recording_duration: float | None = None,
    min_teacher_silence: float = 180.0,
) -> TranscriptMetrics:
    segments = transcript.segments
    duration = max(recording_duration or 0.0, transcript.duration)
    teacher = [s for s in segments if s.role.kind is RoleKind.TEACHER]

    words = [len(s.text.split()) for s in segments]
    teacher_words = sum(len(s.text.split()) for s in teacher)
    total_words = sum(words)

    addressed: dict[str, int] = {}
    for seg in teacher:
        for number in _STUDENT_ROLE.findall(seg.text):
            addressed[number] = addressed.get(number, 0) + 1

    silences = tuple(
        Span(start=a.end, seconds=b.start - a.end)
        for a, b in zip(teacher, teacher[1:], strict=False)
        if b.start - a.end >= min_teacher_silence
    )
    last = max((s.end for s in teacher), default=None)

    problems, checks = [], 0
    for seg in segments:
        if seg.role.kind is RoleKind.TEACHER and _SOUND_CHECK.search(seg.text):
            checks += 1
        elif _SOUND_PROBLEM.search(seg.text) and (
            # students: any complaint; teacher and unknown speakers (no .vtt, B12): hearing/connection only
            seg.role.kind is RoleKind.STUDENT or _TEACHER_SOUND_PROBLEM.search(seg.text)
        ):
            problems.append(TranscriptEvent(seg.start, seg.role.label, seg.text))

    minutes = duration / 60 if duration else 0.0
    return TranscriptMetrics(
        duration=duration,
        teacher_words=teacher_words,
        total_words=total_words,
        teacher_talk_share=teacher_words / total_words if total_words else 0.0,
        teacher_questions_per_minute=sum(s.text.count("?") for s in teacher) / minutes if minutes else 0.0,
        students_speaking=len({s.role for s in segments if s.role.kind is RoleKind.STUDENT}),
        students_addressed=len(addressed),
        student_mentions=sum(addressed.values()),
        teacher_silences=silences,
        teacher_last_spoke=last,
        minutes_after_teacher_last_spoke=(duration - last) / 60 if last is not None else 0.0,
        sound_problems=tuple(problems),
        teacher_sound_checks=checks,
    )
