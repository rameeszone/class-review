"""Assess one class recording from the command line (local; the same pipeline the app uses).

Usage:  python scripts/assess.py VIDEO [--vtt TRANSCRIPT.vtt] [--no-llm]
--no-llm skips the language model (free): criteria C1 to C5 are then "not assessable".
With the LLM, only the anonymised transcript and measured numbers are sent (one PAID call).
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.application.assess_recording import AssessmentRequest  # noqa: E402
from app.application.ports import MediaError  # noqa: E402
from app.bootstrap import build_assess_recording  # noqa: E402
from app.config import Settings  # noqa: E402
from app.ui.text_report import render_text  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser(description="Assess one class recording.")
    parser.add_argument("video", type=Path)
    parser.add_argument("--vtt", type=Path, default=None)
    parser.add_argument("--no-llm", action="store_true", help="skip the language model (no cost)")
    args = parser.parse_args()

    pipeline = build_assess_recording(Settings.from_env(), use_llm=not args.no_llm)
    try:
        report = pipeline.run(AssessmentRequest(args.video, args.vtt),
                              progress=lambda step, f: print(f"  {f:4.0%} {step}", file=sys.stderr))
    except MediaError as err:
        print(f"Could not assess the recording: {err}", file=sys.stderr)
        return 2
    print(render_text(report))
    return 0


if __name__ == "__main__":
    sys.exit(main())
