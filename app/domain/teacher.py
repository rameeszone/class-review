"""Assign anonymous roles to speakers. Pure domain rule (D5 layer a)."""

from __future__ import annotations

from collections import Counter

from app.domain.models import TEACHER, Role, RoleKind, Transcript


def assign_roles(transcript: Transcript) -> dict[str, Role]:
    """Map each speaker label to a role.

    The teacher is the speaker who asks the most questions (most words breaks a tie): in the
    samples a talkative student can out-talk the teacher, but never out-asks them.
    Students are numbered S1..Sn by how much they speak. Returns {} when there are no labels.
    """
    questions: Counter[str] = Counter()
    words: Counter[str] = Counter()
    for seg in transcript.segments:
        if seg.speaker:
            questions[seg.speaker] += seg.text.count("?")
            words[seg.speaker] += len(seg.text.split())
    if not words:
        return {}

    teacher = max(words, key=lambda s: (questions[s], words[s]))
    roles = {teacher: TEACHER}
    students = sorted((s for s in words if s != teacher), key=lambda s: (-words[s], s))
    for number, speaker in enumerate(students, start=1):
        roles[speaker] = Role(RoleKind.STUDENT, number)
    return roles
