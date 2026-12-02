"""Local-only: English coverage of the sample transcripts (D6), to set the band thresholds.

Usage:  python scripts/language_check.py [DATA_DIR]      (default: data/)
Prints numbers only (never transcript text).
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.bootstrap import (  # noqa: E402
    build_english_lexicon,
    build_language_thresholds,
    build_transcript_reader,
    build_vocabulary,
)
from app.config import Settings  # noqa: E402
from app.domain.anonymise import anonymise  # noqa: E402
from app.domain.language import assess_language  # noqa: E402
from app.domain.teacher import assign_roles  # noqa: E402


def _file_id(path: Path) -> str:
    code = re.search(r"B\d{3}", path.name)
    return f"{path.parent.name}/{code.group(0) if code else path.stem.split()[1]}"


def main(data_dir: Path) -> None:
    settings = Settings.from_env()
    reader, vocab = build_transcript_reader(), build_vocabulary(settings)
    lexicon, thresholds = build_english_lexicon(settings), build_language_thresholds(settings)
    print(f"thresholds: high={thresholds.high} low={thresholds.low}  "
          f"lexicon min_zipf={settings.language_min_zipf}")
    print(f"{'file':24s} {'words':>6s} {'coverage':>8s} {'band':>6s} {'min 5-min window':>16s} "
          f"{'windows below low':>17s}")
    for path in sorted(data_dir.glob("*/*.vtt")):
        t = reader.read(path)
        report = assess_language(anonymise(t, assign_roles(t), vocab), lexicon, thresholds)
        judged = [w.coverage for w in report.windows if w.coverage is not None]
        worst = min(judged, default=float("nan"))
        print(f"{_file_id(path):24s} {report.words:6d} {report.coverage:8.3f} {report.band.value:>6s} "
              f"{worst:16.3f} {len(report.unreliable_windows):6d} of {len(judged):d}")


if __name__ == "__main__":
    main(Path(sys.argv[1]) if len(sys.argv) > 1 else Path("data"))
