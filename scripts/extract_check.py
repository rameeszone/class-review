"""Local-only: run the media extractor on the sample recordings. Prints numbers only.

Usage:  python scripts/extract_check.py [DATA_DIR]      (default: data/)
Each recording is extracted into its own temp run folder, which is deleted straight after.
"""

from __future__ import annotations

import math
import re
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.bootstrap import build_media_extractor, build_workspace  # noqa: E402
from app.config import Settings  # noqa: E402


def _file_id(path: Path) -> str:
    code = re.search(r"B\d{3}", path.name)
    return f"{path.parent.name}/{code.group(0) if code else path.stem.split()[-1]}"


def main(data_dir: Path) -> None:
    settings = Settings.from_env()
    extractor, workspace = build_media_extractor(settings), build_workspace(settings)
    print(f"frame interval {settings.frame_interval_seconds}s, width {settings.frame_width}px")
    print(f"{'file':24s} {'min':>6s} {'audio':>5s} {'video':>5s} {'frames':>6s} {'expected':>8s} "
          f"{'seconds':>7s}  problems")
    total = 0.0
    for path in sorted(p for p in data_dir.glob("*/*.mp4")):
        with workspace.run_folder() as folder:
            start = time.perf_counter()
            media = extractor.extract(path, folder)
            took = time.perf_counter() - start
        total += took
        expected = math.floor(media.duration / settings.frame_interval_seconds) + 1
        print(f"{_file_id(path):24s} {media.duration / 60:6.1f} {media.has_audio!s:>5s} "
              f"{media.has_video!s:>5s} {len(media.frames):6d} {expected:8d} {took:7.1f}  "
              f"{', '.join(media.problems) or '-'}")
    print(f"total extraction time: {total:.0f} s")


if __name__ == "__main__":
    main(Path(sys.argv[1]) if len(sys.argv) > 1 else Path("data"))
