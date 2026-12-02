"""Page helpers and a Streamlit AppTest smoke test of the real page (no media, no LLM, no cost)."""

from pathlib import Path

from streamlit.testing.v1 import AppTest

from app.application.assess_recording import AssessmentReport, RecordingFacts
from app.domain.models import TranscriptSource
from app.domain.rating import rate
from app.domain.rubric import Observation, assessed, information, not_assessable
from app.ui.streamlit_view import criteria_rows, result_line

MAIN = str(Path(__file__).resolve().parents[2] / "app" / "main.py")


def _report():
    results = (assessed("C1", 5, Observation("Warm opening", 50.0)),
               assessed("C7", 2, Observation("Face hidden")),
               not_assessable("C4", "No transcript."), information("C10", Observation("Teacher 60%")))
    facts = RecordingFacts(2700.0, True, True, TranscriptSource.VTT, None, True)
    return AssessmentReport(rate(results), facts, (), (("Rating", 0.1),))


def test_result_line_states_the_rating_in_words():
    assert result_line(_report()) == "Rating: Average (score 3.7 of 5)"  # (2*5 + 1.5*2) / 3.5 = 3.71 < 3.72


def test_criteria_rows_have_text_results_and_evidence():
    rows = {r["Criterion"].split(".")[0]: r for r in criteria_rows(_report())}
    assert rows["C1"]["Result"] == "5 of 5" and rows["C1"]["Main evidence"] == "At 0:50: Warm opening"
    assert rows["C4"]["Result"] == "Not assessable" and rows["C4"]["Main evidence"] == "No transcript."
    assert rows["C10"]["Result"] == "Information only"
    assert set(rows["C1"]) == {"Criterion", "Result", "Type", "Main evidence"}


def test_page_renders_with_real_headings_and_no_errors():
    at = AppTest.from_file(MAIN, default_timeout=60).run()
    assert not at.exception
    assert at.title[0].value == "Class quality review"
    headers = [h.value for h in at.header]
    assert headers == ["How your recording is handled", "1. Provide the recording", "2. Run the assessment"]
    assert at.radio[0].label == "How do you want to provide the recording?"


def test_assess_without_input_asks_for_a_recording():
    at = AppTest.from_file(MAIN, default_timeout=60).run()
    at.button[0].click().run()
    assert at.error[0].value.startswith("Please upload a recording or paste a link first.")
    assert "may still be uploading" in at.error[0].value


def test_link_option_shows_a_labelled_text_box():
    at = AppTest.from_file(MAIN, default_timeout=60).run()
    at.radio[0].set_value("Paste a link").run()
    assert at.text_input[0].label.startswith("Link to the recording")
