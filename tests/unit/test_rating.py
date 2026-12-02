from app.domain.language import LanguageBand
from app.domain.models import TranscriptSource
from app.domain.rating import Confidence, Rating, RatingPolicy, rate
from app.domain.rubric import Observation, assessed, information, not_assessable

ALL_SCORED = ("C1", "C2", "C3", "C4", "C5", "C6", "C7", "C8", "C9", "C11", "C12")


def _all(score):
    return tuple(assessed(c, score, Observation(f"{c} note")) for c in ALL_SCORED)


def test_uniform_scores_give_that_score_and_rating():
    a = rate(_all(5))
    assert a.score == 5 and a.rating is Rating.EXCELLENT and a.confidence is Confidence.HIGH
    assert rate(_all(1)).rating is Rating.POOR
    assert a.coverage == 1.0


def test_weights_are_renormalised_over_assessable_criteria():
    results = (assessed("C1", 5), assessed("C7", 2), not_assessable("C4", "no audio"), information("C10"))
    a = rate(results)
    w = RatingPolicy().weights
    assert a.score == (w["C1"] * 5 + w["C7"] * 2) / (w["C1"] + w["C7"])


def test_info_criteria_never_count():
    a = rate((assessed("C1", 4), information("C10", Observation("talk"))))
    assert a.score == 4


def test_rating_cutoffs():
    p = RatingPolicy(average=2.9, good=3.6, excellent=4.2)
    assert [p.rating(s).value for s in (2.0, 2.9, 3.6, 4.2)] == ["Poor", "Average", "Good", "Excellent"]


def test_confidence_reasons():
    full = _all(4)
    assert rate(full, language=LanguageBand.MEDIUM).confidence is Confidence.MEDIUM
    low = rate(full, language=LanguageBand.LOW)
    assert low.confidence is Confidence.LOW and "not readable English" in low.confidence_reasons[0]
    asr = rate(full, source=TranscriptSource.ASR)
    assert asr.confidence is Confidence.MEDIUM and "speech recognition" in asr.confidence_reasons[0]


def test_low_coverage_lowers_confidence():
    only_two = (assessed("C1", 5), assessed("C3", 5))
    a = rate(only_two)
    assert a.coverage < 0.5 and a.confidence is Confidence.LOW


def test_nothing_assessable():
    a = rate((not_assessable("C7", "no video"),))
    assert a.rating is None and a.score is None and a.confidence is Confidence.LOW


def test_strengths_and_weaknesses():
    results = (assessed("C1", 5, Observation("warm start")), assessed("C4", 1, Observation("no homework")),
               assessed("C7", 2, Observation("face hidden")), assessed("C3", 4, Observation("named all")))
    a = rate(results)
    assert [k.criterion for k in a.strengths] == ["C1", "C3"]
    assert [k.criterion for k in a.weaknesses] == ["C4", "C7"]
    assert a.weaknesses[0].observation.text == "no homework"


def test_calibrated_cutoffs():
    p = RatingPolicy()
    assert (p.average, p.good, p.excellent) == (2.88, 3.72, 4.05)


def test_quality_gate_two_serious_technical_problems_make_it_poor():
    good_teaching = tuple(assessed(c, 5) for c in ("C1", "C2", "C3", "C4", "C5", "C6", "C9", "C11"))
    gated = rate((*good_teaching, assessed("C7", 4), assessed("C8", 1), assessed("C12", 2)))
    assert gated.rating is Rating.POOR and gated.gated and gated.score > 4
    assert gated.technical_problems == ("the 8x8 branded background was not used",
                                        "repeated sound or connection problems")


def test_quality_gate_needs_two_problems_and_can_be_disabled():
    teaching = tuple(assessed(c, 5) for c in ("C1", "C2", "C3", "C4", "C5", "C6", "C9", "C11", "C7", "C12"))
    one = rate((*teaching, assessed("C8", 1)))
    assert not one.gated and one.rating is Rating.EXCELLENT and len(one.technical_problems) == 1
    two = (*teaching[:-2], assessed("C7", 1), assessed("C12", 1), assessed("C8", 5))
    assert rate(two, RatingPolicy(quality_gate_flags=0)).gated is False
