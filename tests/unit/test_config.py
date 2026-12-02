from app.config import Settings


def test_defaults_when_environment_is_empty():
    assert Settings.from_env({}) == Settings()


def test_values_are_read_from_prefixed_variables():
    s = Settings.from_env({"CLASS_REVIEW_LANGUAGE_HIGH": "0.99", "CLASS_REVIEW_VOCAB_MIN_ZIPF": "4"})
    assert s.language_high == 0.99 and s.vocab_min_zipf == 4.0
    assert s.language_low == Settings().language_low
