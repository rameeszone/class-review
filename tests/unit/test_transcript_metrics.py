from app.domain.anonymise import anonymise
from app.domain.models import Segment, Transcript, TranscriptSource
from app.domain.teacher import assign_roles
from app.domain.transcript_metrics import compute_transcript_metrics


class AllCommon:
    def is_common(self, word: str) -> bool:
        return True


def _metrics(rows, duration=None, min_silence=180.0):
    """rows: (start, end, speaker, text). Made-up names only."""
    t = Transcript(tuple(Segment(a, b, spk, text) for a, b, spk, text in rows), TranscriptSource.VTT)
    anon = anonymise(t, assign_roles(t), AllCommon())
    return compute_transcript_metrics(anon, duration, min_silence)


TEACH, KIAAN, MEERA = "Ilvana Morrick", "Kiaan Dorsel", "Meera Pell"


def test_talk_share_questions_and_students():
    m = _metrics([
        (0, 5, TEACH, "Kiaan what is the best move? Meera?"),
        (6, 8, KIAAN, "knight to f3"),
        (9, 12, TEACH, "good, Kiaan"),
        (13, 14, MEERA, "yes"),
    ], duration=120)
    assert m.teacher_words == 9 and m.total_words == 13
    assert round(m.teacher_talk_share, 2) == 0.69
    assert m.teacher_questions_per_minute == 1.0  # 2 questions in 2 minutes
    assert m.students_speaking == 2 and m.students_addressed == 2 and m.student_mentions == 3


def test_teacher_silences_and_leaving_early():
    m = _metrics([
        (0, 10, TEACH, "hello?"),
        (300, 310, TEACH, "back again?"),  # 290 s silence
        (320, 330, KIAAN, "okay"),
        (400, 410, TEACH, "bye?"),  # 90 s: below the threshold
        (900, 910, KIAAN, "hello?"),
    ], duration=1500)
    assert [(s.start, s.seconds) for s in m.teacher_silences] == [(10, 290)]
    assert m.teacher_last_spoke == 410
    assert round(m.minutes_after_teacher_last_spoke, 2) == round((1500 - 410) / 60, 2)


def test_sound_problems_are_found_and_routine_checks_counted_apart():
    m = _metrics([
        (0, 3, TEACH, "Can you hear me?"),
        (4, 6, KIAAN, "Sir, can you be a little louder?"),
        (7, 9, MEERA, "My screen is frozen"),
        (10, 12, TEACH, "I can't hear you properly, okay?"),
        (13, 15, KIAAN, "I can see the board"),
        (16, 18, TEACH, "Kiaan, I can't see you, turn on your camera?"),  # a student's camera: not sound
    ])
    assert m.teacher_sound_checks == 1
    assert [(e.timestamp, e.role) for e in m.sound_problems] == [(4, "S1"), (7, "S2"), (10, "Teacher")]


def test_empty_transcript():
    m = _metrics([])
    assert m.total_words == 0 and m.teacher_talk_share == 0.0 and m.teacher_last_spoke is None


def test_unknown_speakers_count_only_hearing_problems():
    t = Transcript((
        Segment(0, 2, None, "I can't see people who have their cameras off."),
        Segment(3, 5, None, "So I cannot hear properly."),
    ), TranscriptSource.ASR)
    m = compute_transcript_metrics(anonymise(t, {}, AllCommon()))
    assert [e.timestamp for e in m.sound_problems] == [3]
