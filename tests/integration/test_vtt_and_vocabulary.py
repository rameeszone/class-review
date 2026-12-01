from pathlib import Path

import pytest

from app.adapters.transcript.vtt_reader import VttTranscriptReader
from app.domain.anonymise import anonymise
from app.domain.models import TranscriptSource
from app.domain.teacher import assign_roles

pytestmark = pytest.mark.integration

FIXTURE = Path(__file__).resolve().parents[1] / "fixtures" / "synthetic_zoom.vtt"
FIXTURE_NAMES = ["Ilvana", "Morrick", "Kiaan", "Kian", "Dorsel", "Tavrinder", "Tavrindar"]


def test_vtt_reader_parses_zoom_cues():
    t = VttTranscriptReader().read(FIXTURE)
    assert t.source is TranscriptSource.VTT
    assert len(t.segments) == 7
    first = t.segments[0]
    assert (first.start, first.end, first.speaker) == (5.0, 8.5, "Ilvana Morrick")
    assert t.segments[4].text == "Today we learn the Sicilian Dragon. Who knows what a fork is?"
    assert t.segments[4].start == pytest.approx(62.1)
    assert t.segments[6].speaker is None  # cue without an id and without a speaker
    assert t.duration == 123.0


def test_wordfreq_vocabulary_keeps_words_and_chess_terms_but_not_names():
    pytest.importorskip("wordfreq")
    from app.adapters.text.wordfreq_vocabulary import WordfreqVocabulary

    vocab = WordfreqVocabulary(min_zipf=3.5)
    for word in ["Okay", "homework", "Checkmate", "zugzwang", "Sicilian", "Rook"]:
        assert vocab.is_common(word), word
    for word in ["Ilvana", "Tavrinder", "Zorvath"]:
        assert not vocab.is_common(word), word


def test_end_to_end_no_fixture_name_survives():
    pytest.importorskip("wordfreq")
    from app.adapters.text.wordfreq_vocabulary import WordfreqVocabulary

    t = VttTranscriptReader().read(FIXTURE)
    anon = anonymise(t, assign_roles(t), WordfreqVocabulary())
    text = " ".join(s.text for s in anon.segments)
    for name in FIXTURE_NAMES:
        assert name not in text, name
    assert "Sicilian Dragon" in text and "knight" in text
