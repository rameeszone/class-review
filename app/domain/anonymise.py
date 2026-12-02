"""Anonymise a transcript before any LLM call (decision D5). Pure domain rule.

Layers, in order:
  (a) speaker labels -> roles (Teacher, S1..Sn), via domain.teacher.assign_roles;
  (b) name parts from the labels, fuzzy-matched in the text -> the same role;
  (c) catch-all: any capitalised word that is not a common word (Vocabulary) -> [NAME];
  (d) regex masks for emails, URLs and long digit runs (phone numbers, meeting IDs).
"""

from __future__ import annotations

import re

from app.domain.models import (
    _ANONYMISER_KEY,
    UNKNOWN,
    AnonymisedSegment,
    AnonymisedTranscript,
    Role,
    Transcript,
    Vocabulary,
)

NAME_MASK = "[NAME]"

# Words in Zoom display names that are not part of a person's name.
DEVICE_WORDS = frozenset({
    "iphone", "ipad", "android", "galaxy", "phone", "samsung", "redmi", "vivo", "oppo", "realme",
    "oneplus", "xiaomi", "poco", "nokia", "motorola", "pixel", "tab", "tablet", "laptop", "desktop",
    "mobile", "macbook", "pc", "zoom", "user", "guest", "mom", "mum", "dad", "mother", "father",
    "family", "home", "class", "the", "and", "admin", "host", "teacher", "student",
})

_WORD = re.compile(r"[^\W\d_]+")
_POSSESSIVE = re.compile(r"['’]s\b", re.IGNORECASE)
_EMAIL = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")
_URL = re.compile(r"\b(?:https?://|www\.)\S+", re.IGNORECASE)
_LONG_NUMBER = re.compile(r"(?<!\w)\+?\d(?:[ -]?\d){6,}(?!\w)")  # 7+ digits


def name_key(word: str) -> str:
    """Spelling-tolerant key: lowercase letters, no 'h', no doubled letters (Gautam ~ Gautham)."""
    key = re.sub(r"[^a-z]", "", word.lower()).replace("h", "")
    return re.sub(r"(.)\1+", r"\1", key)


def _within_one_edit(a: str, b: str) -> bool:
    if a == b:
        return True
    if abs(len(a) - len(b)) > 1:
        return False
    if len(a) > len(b):
        a, b = b, a
    i = j = edits = 0
    while i < len(a) and j < len(b):
        if a[i] != b[j]:
            edits += 1
            if edits > 1:
                return False
            if len(a) == len(b):
                i += 1
            j += 1
        else:
            i += 1
            j += 1
    return edits + (len(b) - j) <= 1


def _label_name_parts(label: str) -> list[str]:
    words = _WORD.findall(_POSSESSIVE.sub(" ", label))
    return [w for w in words if len(w) >= 3 and w.lower() not in DEVICE_WORDS]


class _NameIndex:
    """Name parts from the speaker labels, looked up with spelling tolerance (layer b)."""

    def __init__(self, roles: dict[str, Role]) -> None:
        self._by_key: dict[str, Role] = {}
        for label, role in roles.items():
            for part in _label_name_parts(label):
                key = name_key(part)
                if len(key) >= 3:
                    self._by_key.setdefault(key, role)

    def find(self, word: str) -> Role | None:
        key = name_key(word)
        if len(key) < 3:
            return None
        if key in self._by_key:
            return self._by_key[key]
        if len(key) >= 5:
            for known, role in self._by_key.items():
                if known[0] == key[0] and len(known) >= 5 and _within_one_edit(known, key):
                    return role
        return None


def _is_capitalised(word: str) -> bool:
    """Title case ('Arjun'), not all caps ('HW', 'OK'): ASR writes names in title case."""
    return word[0].isupper() and any(c.islower() for c in word[1:])


# Common sentence openers that may be followed by a comma; kept even under the stricter name test.
OPENERS = frozenset({
    "okay", "ok", "alright", "yes", "yeah", "no", "so", "now", "well", "good", "great", "nice", "right",
    "sorry", "hello", "hi", "hey", "wait", "correct", "excellent", "awesome", "brilliant", "perfect",
    "super", "fine", "exactly", "absolutely", "actually", "basically", "anyway", "then", "also", "and",
    "but", "first", "next", "finally", "everyone", "everybody", "guys", "sir", "madam", "please", "thanks",
    "thank", "bye", "see", "listen", "look", "come", "today", "tomorrow", "yesterday",
})


def _name_position(text: str, start: int, end: int) -> bool:
    """Where a capitalised word is most likely a name (D5 hardening, found in B12):
    in the middle of a sentence, or opening a sentence as a direct address ("Kiaan, your move")."""
    before = text[:start].rstrip()
    sentence_start = before == "" or before[-1] in ".?!"
    if not sentence_start:
        return True
    return text[end:end + 1] == ","


def _mask_text(text: str, names: _NameIndex, vocabulary: Vocabulary, strict: Vocabulary) -> str:
    text = _EMAIL.sub("[EMAIL]", text)
    text = _URL.sub("[URL]", text)
    text = _LONG_NUMBER.sub("[NUMBER]", text)

    def replace(match: re.Match[str]) -> str:
        word = match.group(0)
        capitalised = _is_capitalised(word)
        common = vocabulary.is_common(word)
        role = names.find(word)
        if role is not None and (capitalised or not common):
            return role.label
        if capitalised and not common:
            return NAME_MASK
        if (capitalised and word.lower() not in OPENERS and not strict.is_common(word)
                and _name_position(text, match.start(), match.end())):
            return NAME_MASK
        return word

    return _WORD.sub(replace, text)


def anonymise(
    transcript: Transcript,
    roles: dict[str, Role],
    vocabulary: Vocabulary,
    strict_vocabulary: Vocabulary | None = None,
) -> AnonymisedTranscript:
    """Return the transcript with every speaker replaced by a role and names masked in the text.

    `strict_vocabulary` (a list of only very common words, plus chess terms) applies where a capitalised
    word is most likely a name: mid-sentence, or as a direct address at the start ("Kiaan, ...").
    Without it, `vocabulary` is used everywhere (the original D5 rule).
    """
    strict = strict_vocabulary or vocabulary
    names = _NameIndex(roles)
    segments = tuple(
        AnonymisedSegment(
            start=seg.start,
            end=seg.end,
            role=roles.get(seg.speaker, UNKNOWN) if seg.speaker else UNKNOWN,
            text=_mask_text(seg.text, names, vocabulary, strict),
        )
        for seg in transcript.segments
    )
    return AnonymisedTranscript(segments=segments, source=transcript.source, _key=_ANONYMISER_KEY)
