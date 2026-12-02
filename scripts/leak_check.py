"""Local-only check of the anonymiser on real transcripts (D5 layer e). Prints counts only.

Usage:  python scripts/leak_check.py [DATA_DIR]      (default: data/)

For each .vtt it counts name parts from the speaker labels that are still in the anonymised text:
  - leaks: in title case, as a name would be written (target 0);
  - lower: in lower case (usually an ordinary word that happens to equal a name; reported for review).
It never prints a name or any transcript text.
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.bootstrap import build_strict_vocabulary, build_transcript_reader, build_vocabulary  # noqa: E402
from app.config import Settings  # noqa: E402
from app.domain.anonymise import NAME_MASK, _label_name_parts, anonymise, name_key  # noqa: E402
from app.domain.teacher import assign_roles  # noqa: E402

_WORD = re.compile(r"[^\W\d_]+")


def _file_id(path: Path) -> str:
    code = re.search(r"B\d{3}", path.name)
    return f"{path.parent.name}/{code.group(0) if code else path.stem.split()[1]}"


def main(data_dir: Path) -> int:
    settings = Settings.from_env()
    reader, vocabulary = build_transcript_reader(), build_vocabulary(settings)
    strict = build_strict_vocabulary(settings)
    total = 0
    print(f"{'file':26s} {'segments':>8s} {'speakers':>8s} {'name parts':>10s} {'leaks':>6s} "
          f"{'lower':>6s} {'[NAME]':>7s}")
    for path in sorted(data_dir.glob("*/*.vtt")):
        transcript = reader.read(path)
        roles = assign_roles(transcript)
        keys = {name_key(p) for label in roles for p in _label_name_parts(label)}
        keys = {k for k in keys if len(k) >= 3}
        anon = anonymise(transcript, roles, vocabulary, strict)
        leaks = lower = masks = 0
        for seg in anon.segments:
            masks += seg.text.count(NAME_MASK)
            for word in _WORD.findall(seg.text):
                if name_key(word) in keys:
                    if word[0].isupper():
                        leaks += 1
                    else:
                        lower += 1
        total += leaks
        print(f"{_file_id(path):26s} {len(anon.segments):8d} {len(roles):8d} {len(keys):10d} {leaks:6d} "
              f"{lower:6d} {masks:7d}")
    print(f"\nTotal title-case leaks: {total} (target 0)")
    return 0 if total == 0 else 1


if __name__ == "__main__":
    sys.exit(main(Path(sys.argv[1]) if len(sys.argv) > 1 else Path("data")))
