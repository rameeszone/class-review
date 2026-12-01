from app.domain.models import TEACHER, Role, RoleKind, Segment, Transcript, TranscriptSource
from app.domain.teacher import assign_roles


def _transcript(*rows: tuple[str | None, str]) -> Transcript:
    return Transcript(
        segments=tuple(Segment(float(i), float(i) + 1, spk, text) for i, (spk, text) in enumerate(rows)),
        source=TranscriptSource.VTT,
    )


def test_teacher_is_the_speaker_with_most_questions_even_when_a_student_talks_more():
    t = _transcript(
        ("Chatty Kid", "I played a very long game yesterday and I won it with a nice attack on the king"),
        ("Real Teacher", "Who can tell me the best move? Why?"),
        ("Chatty Kid", "Then I also played another game and I lost that one sadly"),
    )
    assert assign_roles(t)["Real Teacher"] == TEACHER


def test_most_words_breaks_a_question_tie():
    t = _transcript(("A", "One?"), ("B", "Two? and many more words here"))
    assert assign_roles(t)["B"] == TEACHER


def test_students_are_numbered_by_how_much_they_speak():
    t = _transcript(
        ("Teach", "What? Why? How?"),
        ("Quiet", "yes"),
        ("Talkative", "I think the knight goes there"),
    )
    roles = assign_roles(t)
    assert roles["Talkative"] == Role(RoleKind.STUDENT, 1)
    assert roles["Quiet"] == Role(RoleKind.STUDENT, 2)


def test_no_speaker_labels_gives_no_roles():
    assert assign_roles(_transcript((None, "Hello?"), (None, "Hi"))) == {}
