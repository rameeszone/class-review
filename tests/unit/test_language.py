import pytest

from app.domain.anonymise import anonymise
from app.domain.language import LanguageBand, LanguageThresholds, assess_language
from app.domain.models import Segment, Transcript, TranscriptSource

ENGLISH = frozenset({
    "the", "knight", "moves", "in", "an", "shape", "and", "can", "jump", "over", "other", "pieces",
    "good", "very", "well", "done",
})


class FakeLexicon:
    def is_common(self, word: str) -> bool:
        return word.lower() in ENGLISH


THRESHOLDS = LanguageThresholds(high=0.95, low=0.6)
EN = "the knight moves in an shape and can jump over other pieces"  # 12 words, all English
XX = "kandipa keriga nammal ithu cheyyum ennu parayum allo pinne athu sheri aanu"  # 12 non-English


def _anon(*texts_at: tuple[float, str]):
    t = Transcript(
        segments=tuple(Segment(at, at + 2, "Teach", text) for at, text in texts_at),
        source=TranscriptSource.VTT,
    )
    return anonymise(t, {}, FakeLexicon())


def test_english_transcript_is_high():
    report = assess_language(_anon((0, EN), (10, EN)), FakeLexicon(), THRESHOLDS)
    assert report.coverage == 1.0 and report.band is LanguageBand.HIGH and report.words == 24


def test_non_english_transcript_is_low():
    report = assess_language(_anon((0, XX), (10, XX)), FakeLexicon(), THRESHOLDS)
    assert report.coverage == 0.0 and report.band is LanguageBand.LOW


def test_mixed_transcript_is_medium_and_flags_the_unreliable_window():
    report = assess_language(
        _anon((0, EN), (10, EN), (20, EN), (400, XX), (410, XX)),
        FakeLexicon(), THRESHOLDS, window_seconds=300, min_window_words=20,
    )
    assert report.band is LanguageBand.MEDIUM
    assert [w.start for w in report.unreliable_windows] == [300.0]


def test_masks_and_roles_are_not_counted_as_words():
    report = assess_language(_anon((0, "[NAME] S3 the knight")), FakeLexicon(), THRESHOLDS)
    assert report.words == 2 and report.coverage == 1.0


def test_windows_with_too_few_words_are_not_judged():
    report = assess_language(_anon((0, "the knight")), FakeLexicon(), THRESHOLDS, min_window_words=20)
    assert report.windows[0].coverage is None and report.unreliable_windows == ()


def test_empty_transcript_is_low():
    report = assess_language(_anon(), FakeLexicon(), THRESHOLDS)
    assert report.words == 0 and report.band is LanguageBand.LOW


@pytest.mark.parametrize(("high", "low"), [(0.5, 0.6), (1.2, 0.5), (0.9, -0.1)])
def test_thresholds_must_be_ordered_and_within_0_and_1(high, low):
    with pytest.raises(ValueError):
        LanguageThresholds(high=high, low=low)
