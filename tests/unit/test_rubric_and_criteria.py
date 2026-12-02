import pytest

from app.domain.criteria.audio import voice_energy
from app.domain.criteria.info import talk_balance
from app.domain.criteria.presence import teacher_presence
from app.domain.criteria.sound import sound_and_connection
from app.domain.criteria.visual import background, face_visible, lighting
from app.domain.metrics import AudioMetrics, Span, TranscriptEvent, TranscriptMetrics, VisualMetrics
from app.domain.rubric import RUBRIC, CriterionResult, CriterionStatus, clock, score_from

# ---------------------------------------------------------------- rubric helpers


def test_rubric_has_the_twelve_locked_criteria():
    assert [c.id for c in RUBRIC] == [f"C{i}" for i in range(1, 13)]


@pytest.mark.parametrize(("value", "expected"), [(0.05, 1), (0.10, 2), (0.3, 3), (0.35, 4), (0.9, 5)])
def test_score_from(value, expected):
    assert score_from(value, (0.10, 0.20, 0.35, 0.50)) == expected


def test_score_from_lower_is_better():
    assert [score_from(v, (1, 3, 5, 7), higher_is_better=False) for v in (0, 2, 4, 6, 9)] == [5, 4, 3, 2, 1]


def test_clock():
    assert (clock(75), clock(3725)) == ("1:15", "1:02:05")


def test_result_validation():
    with pytest.raises(ValueError):
        CriterionResult("C99", CriterionStatus.INFO)
    with pytest.raises(ValueError):
        CriterionResult("C7", CriterionStatus.ASSESSED, None)
    with pytest.raises(ValueError):
        CriterionResult("C7", CriterionStatus.ASSESSED, 6)


# ---------------------------------------------------------------- visual


def _visual(ratio=0.6, absence=None, bright=100.0, bg=0.9, frames=100, tile=True):
    return VisualMetrics(frames, tile, ratio, absence, bright, bg, ())


def test_face_visible_scores_and_cites_the_longest_absence():
    r = face_visible(_visual(ratio=0.02, absence=Span(2280, 3090)))
    assert r.score == 1
    assert "38:00 to 1:29:30" in r.observations[1].text and r.observations[1].timestamp == 2280
    assert "camera" not in " ".join(o.text for o in r.observations).lower()
    assert face_visible(_visual(ratio=0.62)).score == 5


def test_no_video_or_no_face_at_all():
    assert face_visible(_visual(frames=0)).status is CriterionStatus.NOT_ASSESSABLE
    assert face_visible(_visual(tile=False, ratio=0.0)).score == 1


def test_background_and_lighting():
    assert background(_visual(bg=0.17)).score == 1
    assert "probably not used" in background(_visual(bg=0.17)).observations[0].text
    assert background(_visual(bg=0.95)).score == 5
    assert background(_visual(bg=None)).status is CriterionStatus.NOT_ASSESSABLE
    assert lighting(_visual(bright=64.9)).score == 2
    assert lighting(_visual(bright=None)).status is CriterionStatus.NOT_ASSESSABLE


# ---------------------------------------------------------------- audio


def _audio(db=-22.0, var=5.0, teacher_only=True):
    return AudioMetrics(3000, 0.2, None, db, var, 1000, teacher_only)


def test_voice_energy():
    assert voice_energy(_audio(db=-22.0)).score == 5
    assert voice_energy(_audio(db=-27.5)).score == 1
    flat = voice_energy(_audio(db=-26.4, var=3.9))
    assert flat.score == 1 and "flat" in flat.observations[1].text
    assert voice_energy(None).status is CriterionStatus.NOT_ASSESSABLE
    assert "not separated" in voice_energy(_audio(teacher_only=False)).observations[0].text


# ---------------------------------------------------------------- transcript-based


def _transcript(silences=(), last=3000.0, after=0.5, problems=(), checks=0, words=1000):
    return TranscriptMetrics(3600, 600, words, 0.6, 2.5, 5, 4, 20, tuple(silences), last, after,
                             tuple(problems), checks)


def test_presence():
    assert teacher_presence(_transcript()).score == 5
    left = teacher_presence(_transcript(silences=[Span(600, 350)], after=19.6, last=4180))
    assert left.score == 1 and any("before the recording ends" in o.text for o in left.observations)
    two_long = teacher_presence(_transcript(silences=[Span(1000, 852), Span(2000, 200)]))
    assert two_long.score == 2
    assert teacher_presence(_transcript(last=None)).status is CriterionStatus.NOT_ASSESSABLE


def test_sound_and_connection():
    assert sound_and_connection(_transcript()).score == 5
    complaint = TranscriptEvent(1038, "S2", "Sir, can you be a little louder?")
    r = sound_and_connection(_transcript(problems=[complaint], checks=6))
    assert r.score == 2  # 1 complaint + 4 checks beyond the routine 2
    assert r.observations[0].text.startswith("S2 at 17:18") and "6 times" in r.observations[1].text


def test_talk_balance_is_information_only():
    r = talk_balance(_transcript())
    assert r.status is CriterionStatus.INFO and r.score is None and "60%" in r.observations[0].text


def test_energy_combines_measured_voice_and_llm_tone():
    from app.domain.criteria.audio import combine_energy
    from app.domain.rubric import Observation, assessed, not_assessable

    measured = assessed("C6", 2, Observation("quiet voice"))
    tone = assessed("C6", 5, Observation("warm and encouraging"))
    both = combine_energy(measured, tone)
    assert both.score == 4 and [o.text for o in both.observations] == ["warm and encouraging", "quiet voice"]
    assert combine_energy(measured, None).score == 2
    assert combine_energy(measured, not_assessable("C6", "no transcript")).score == 2


def test_scores_are_plain_ints_even_from_numpy_measurements():
    import json

    import numpy as np

    r = voice_energy(_audio(db=np.float64(-26.4), var=np.float64(5.0)))
    assert type(r.score) is int
    json.dumps({"score": r.score})  # must not raise
