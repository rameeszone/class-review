"""Local-only: visual metrics (criteria 7, 8, 9) on the sample recordings. Prints numbers only.

Usage:  python scripts/visual_check.py [DATA_DIR]      (default: data/)
"""

from __future__ import annotations

import re
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.bootstrap import build_frame_analyser, build_media_extractor, build_workspace  # noqa: E402
from app.config import Settings  # noqa: E402


def _file_id(path: Path) -> str:
    code = re.search(r"B\d{3}", path.name)
    return f"{path.parent.name}/{code.group(0) if code else path.stem.split()[-1]}"


def _mmss(seconds: float) -> str:
    return f"{int(seconds // 60):02d}:{int(seconds % 60):02d}"


def main(data_dir: Path) -> None:
    settings = Settings.from_env()
    extractor, workspace, analyser = (build_media_extractor(settings), build_workspace(settings),
                                      build_frame_analyser(settings))
    print(f"{'file':24s} {'frames':>6s} {'tile':>4s} {'face %':>6s} {'longest absence':>17s} "
          f"{'bright':>6s} {'bg sim':>6s} {'secs':>5s}")
    for path in sorted(data_dir.glob("*/*.mp4")):
        with workspace.run_folder() as folder:
            media = extractor.extract(path, folder)
            start = time.perf_counter()
            m = analyser.analyse(media.frames)
            took = time.perf_counter() - start
        absence = (f"{m.longest_absence.seconds / 60:4.1f}m @{_mmss(m.longest_absence.start)}"
                   if m.longest_absence else "-")
        b, s = m.face_brightness_median, m.background_similarity_median
        bright = f"{b:6.1f}" if b is not None else "     -"
        bg = f"{s:6.2f}" if s is not None else "     -"
        print(f"{_file_id(path):24s} {m.frames:6d} {'yes' if m.teacher_tile_found else 'no':>4s} "
              f"{100 * m.face_visible_ratio:6.0f} {absence:>17s} {bright} {bg} {took:5.1f}")


if __name__ == "__main__":
    main(Path(sys.argv[1]) if len(sys.argv) > 1 else Path("data"))
