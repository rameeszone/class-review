"""Local-only: audio + transcript metrics (criteria 3, 6, 10, 11, 12) on the samples. Numbers only.

Usage:  python scripts/signal_check.py [DATA_DIR]      (default: data/)
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.bootstrap import (  # noqa: E402
    build_audio_analyser,
    build_media_extractor,
    build_transcript_reader,
    build_vocabulary,
    build_workspace,
)
from app.config import Settings  # noqa: E402
from app.domain.anonymise import anonymise  # noqa: E402
from app.domain.models import RoleKind  # noqa: E402
from app.domain.teacher import assign_roles  # noqa: E402
from app.domain.transcript_metrics import compute_transcript_metrics  # noqa: E402


def _key(path: Path) -> str:
    code = re.search(r"B\d{3}", path.name)
    if code:
        return code.group(0)
    return "english" if "english" in path.name.lower() else "malayalam"


def main(data_dir: Path) -> None:
    s = Settings.from_env()
    reader, vocab, extractor = build_transcript_reader(), build_vocabulary(s), build_media_extractor(s)
    audio, workspace = build_audio_analyser(s), build_workspace(s)
    print(f"{'file':24s} {'t.share':>7s} {'q/min':>5s} {'named':>5s} {'spoke':>5s} "
          f"{'silences>=3m':>13s} {'min after':>9s} {'sound S/T':>9s} {'checks':>6s} | "
          f"{'silence%':>8s} {'t.dB':>6s} {'t.var':>5s}")
    for vtt in sorted(data_dir.glob("*/*.vtt")):
        video = next(p for p in vtt.parent.glob("*.mp4") if _key(p) == _key(vtt))
        raw = reader.read(vtt)
        anon = anonymise(raw, assign_roles(raw), vocab)
        with workspace.run_folder() as folder:
            media = extractor.extract(video, folder)
            spans = tuple((g.start, g.end) for g in anon.segments if g.role.kind is RoleKind.TEACHER)
            a = audio.analyse(media.audio_path, spans)
        t = compute_transcript_metrics(anon, media.duration, s.teacher_silence_min_seconds)
        longest = max((x.seconds for x in t.teacher_silences), default=0) / 60
        sil = f"{len(t.teacher_silences)} (max {longest:4.1f}m)" if t.teacher_silences else "0"
        by_students = sum(1 for e in t.sound_problems if e.role != "Teacher")
        by_teacher = len(t.sound_problems) - by_students
        print(f"{vtt.parent.name + '/' + _key(vtt):24s} {t.teacher_talk_share:7.2f} "
              f"{t.teacher_questions_per_minute:5.2f} {t.students_addressed:5d} {t.students_speaking:5d} "
              f"{sil:>13s} {t.minutes_after_teacher_last_spoke:9.1f} {by_students:4d}/{by_teacher:<4d} "
              f"{t.teacher_sound_checks:6d} | {100 * a.silence_ratio:8.0f} {a.teacher_loudness_db:6.1f} "
              f"{a.teacher_variation_db:5.1f}")


if __name__ == "__main__":
    main(Path(sys.argv[1]) if len(sys.argv) > 1 else Path("data"))
