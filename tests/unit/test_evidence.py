from app.domain.anonymise import anonymise
from app.domain.evidence import locate_quote, normalise, parse_clock
from app.domain.models import Segment, Transcript, TranscriptSource
from app.domain.teacher import assign_roles


class AllCommon:
    def is_common(self, word: str) -> bool:
        return True


def _anon():
    t = Transcript((
        Segment(60, 64, "Teach", "Good evening everyone, how was your day?"),
        Segment(65, 67, "Kid", "It was good, we played chess!"),
        Segment(600, 604, "Teach", "For homework, please solve the five puzzles"),
        Segment(605, 608, "Teach", "in the worksheet before next class."),
    ), TranscriptSource.VTT)
    return anonymise(t, assign_roles(t), AllCommon())


def test_normalise_and_parse_clock():
    assert normalise("Good  evening, everyone!") == "good evening everyone"
    assert parse_clock("10:05") == 605 and parse_clock("1:02:03") == 3723
    assert parse_clock("about ten") is None and parse_clock("") is None


def test_quote_found_near_the_cited_time_returns_the_real_start():
    assert locate_quote(_anon(), "how was your day", near=90) == 60  # cited 1:30, really at 1:00


def test_quote_far_from_the_cited_time_is_rejected():
    assert locate_quote(_anon(), "how was your day", near=1500) is None


def test_invented_and_too_short_quotes_are_rejected():
    assert locate_quote(_anon(), "great job everyone, well done", near=60) is None
    assert locate_quote(_anon(), "homework", near=600) is None


def test_quote_may_run_into_the_next_line_of_the_same_speaker():
    assert locate_quote(_anon(), "solve the five puzzles in the worksheet", near=600) == 600
