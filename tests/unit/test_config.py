from app.config import Settings


def test_defaults_when_environment_is_empty():
    assert Settings.from_env({}, dotenv=None) == Settings()


def test_values_are_read_from_prefixed_variables():
    env = {"CLASS_REVIEW_LANGUAGE_HIGH": "0.99", "CLASS_REVIEW_VOCAB_MIN_ZIPF": "4"}
    s = Settings.from_env(env, dotenv=None)
    assert s.language_high == 0.99 and s.vocab_min_zipf == 4.0
    assert s.language_low == Settings().language_low


def test_dotenv_fills_gaps_but_environment_wins(tmp_path):
    env_file = tmp_path / ".env"
    env_file.write_text("# local\nCLASS_REVIEW_LLM_MODEL=from-dotenv\nCLASS_REVIEW_LLM_EFFORT='low'\n")
    s = Settings.from_env({"CLASS_REVIEW_LLM_MODEL": "from-env"}, dotenv=env_file)
    assert s.llm_model == "from-env" and s.llm_effort == "low"


def test_api_key_is_never_shown_in_repr():
    s = Settings(llm_api_key="sk-secret-value")
    assert "sk-secret-value" not in repr(s)


def test_dotenv_with_a_windows_byte_order_mark(tmp_path):
    env_file = tmp_path / ".env"
    env_file.write_bytes("﻿CLASS_REVIEW_LLM_MODEL=bom-ok\n".encode())
    assert Settings.from_env({}, dotenv=env_file).llm_model == "bom-ok"
