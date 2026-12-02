import pytest

from app.domain.anonymise import NAME_MASK, anonymise, name_key
from app.domain.models import (
    AnonymisedTranscript,
    Segment,
    Transcript,
    TranscriptSource,
)
from app.domain.teacher import assign_roles

# All names below are made up. Tests never use anything from data/.


class FakeVocabulary:
    WORDS = frozenset({
        "okay", "good", "evening", "your", "move", "turn", "on", "camera", "today", "we", "learn",
        "the", "rook", "is", "here", "hope", "so", "i", "do", "homework", "call", "me", "at", "rating",
        "can", "you", "join", "meeting", "my", "hw", "please", "email", "it", "to", "see", "link",
    })

    def is_common(self, word: str) -> bool:
        return word.lower() in self.WORDS


def _run(*rows: tuple[str | None, str]) -> list[tuple[str, str]]:
    transcript = Transcript(
        segments=tuple(Segment(float(i), float(i) + 1, spk, text) for i, (spk, text) in enumerate(rows)),
        source=TranscriptSource.VTT,
    )
    result = anonymise(transcript, assign_roles(transcript), FakeVocabulary())
    return [(s.role.label, s.text) for s in result.segments]


def test_speaker_labels_become_roles():
    out = _run(("Ilvana Morrick", "Okay? Good?"), ("Kiaan Dorsel", "Good evening"))
    assert [role for role, _ in out] == ["Teacher", "S1"]


def test_label_names_in_text_become_the_same_role():
    out = _run(("Ilvana Morrick", "Kiaan, your move?"), ("Kiaan Dorsel", "Okay Morrick ma'am"))
    assert out[0][1] == "S1, your move?"
    assert "Teacher" in out[1][1] and "Morrick" not in out[1][1]


def test_spelling_variants_of_label_names_are_caught():
    out = _run(
        ("Ilvana Morrick", "Ishan? Kian? Tavrindar, turn on your camera?"),
        ("Ishaan Pell", "here"),
        ("Kiaan Dorsel", "here"),
        ("Tavrinder Quoll", "here"),
    )
    text = out[0][1]
    assert "Ishan" not in text and "Kian" not in text and "Tavrindar" not in text


def test_device_words_are_not_treated_as_names():
    out = _run(("Ilvana Morrick", "Okay?"), ("Meera's iPhone", "my iPhone camera"))
    assert out[1] == ("S1", "my iPhone camera")


def test_unknown_capitalised_names_are_masked_but_common_words_kept():
    out = _run(("Ilvana Morrick", "Okay Zorvath, today we learn the Rook?"))
    assert out[0][1] == f"Okay {NAME_MASK}, today we learn the Rook?"


def test_all_caps_abbreviations_are_kept():
    out = _run(("Ilvana Morrick", "Do the HW please?"))
    assert out[0][1] == "Do the HW please?"


def test_a_name_that_is_also_a_common_word_is_masked_only_when_capitalised():
    out = _run(("Ilvana Morrick", "I hope so. Hope, your move?"), ("Hope Linden", "okay"))
    assert out[0][1] == "I hope so. S1, your move?"


def test_contact_details_and_meeting_ids_are_masked_but_short_numbers_kept():
    out = _run((
        "Ilvana Morrick",
        "Email me at kid.parent@example.com, call 98765 43210, join meeting 812 3456 7890, "
        "see www.example.org/x, rating 1600?",
    ))
    text = out[0][1]
    assert "[EMAIL]" in text and "[URL]" in text and text.count("[NUMBER]") == 2
    assert "1600" in text and "example" not in text


def test_segments_without_a_speaker_are_unknown():
    assert _run((None, "okay"))[0][0] == "Unknown"


def test_anonymised_transcript_cannot_be_built_outside_the_anonymiser():
    with pytest.raises(TypeError):
        AnonymisedTranscript(segments=(), source=TranscriptSource.VTT)


@pytest.mark.parametrize(("a", "b"), [("Gautam", "Gautham"), ("Ishaan", "Ishan"), ("Kiaan", "Kian")])
def test_name_key_ignores_h_and_doubled_letters(a, b):
    assert name_key(a) == name_key(b)


class StrictVocabulary:
    """Only very common words (the strict list) - 'quellion' and 'correct' are not in it."""

    WORDS = frozenset({"okay", "so", "why", "are", "you", "the", "is", "good", "move", "rook"})

    def is_common(self, word: str) -> bool:
        return word.lower() in self.WORDS


def _run_strict(text: str) -> str:
    vocab = FakeVocabulary()
    vocab_with_name = type("V", (), {"is_common": lambda self, w: w.lower() in vocab.WORDS | {"quellion",
                                                                                             "correct"}})()
    t = Transcript((Segment(0, 1, None, text),), TranscriptSource.ASR)
    return anonymise(t, {}, vocab_with_name, StrictVocabulary()).segments[0].text


def test_common_word_names_are_masked_mid_sentence():
    assert _run_strict("Okay so Quellion, why are you so silent?") == "Okay so [NAME], why are you so silent?"


def test_common_word_names_are_masked_as_a_direct_address_at_the_start():
    assert _run_strict("Quellion, why are you so silent?") == "[NAME], why are you so silent?"


def test_sentence_starts_and_common_openers_are_kept():
    assert _run_strict("Rook is good. Correct, good move.") == "Rook is good. Correct, good move."
