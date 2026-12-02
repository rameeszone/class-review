"""Local-only: rule-based criterion scores (C6, C7, C8, C9, C11, C12) on the samples. Scores only.

Usage:  python scripts/criteria_check.py [DATA_DIR]      (default: data/)
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.bootstrap import (  # noqa: E402
    build_audio_analyser,
    build_frame_analyser,
    build_media_extractor,
    build_transcript_reader,
    build_vocabulary,
    build_workspace,
)
from app.config import Settings  # noqa: E402
from app.domain.anonymise import anonymise  # noqa: E402
from app.domain.criteria.audio import voice_energy  # noqa: E402
from app.domain.criteria.presence import teacher_presence  # noqa: E402
from app.domain.criteria.sound import sound_and_connection  # noqa: E402
from app.domain.criteria.visual import background, face_visible, lighting  # noqa: E402
from app.domain.models import RoleKind  # noqa: E402
from app.domain.rating import rate  # noqa: E402
from app.domain.teacher import assign_roles  # noqa: E402
from app.domain.transcript_metrics import compute_transcript_metrics  # noqa: E402


def _key(path: Path) -> str:
    code = re.search(r"B\d{3}", path.name)
    return code.group(0) if code else ("english" if "english" in path.name.lower() else "malayalam")


def main(data_dir: Path) -> None:
    s = Settings.from_env()
    reader, vocab, extractor = build_transcript_reader(), build_vocabulary(s), build_media_extractor(s)
    frames, audio, workspace = build_frame_analyser(s), build_audio_analyser(s), build_workspace(s)
    print(f"{'file':24s}  C6  C7  C8  C9 C11 C12   rules-only score")
    for vtt in sorted(data_dir.glob("*/*.vtt")):
        video = next(p for p in vtt.parent.glob("*.mp4") if _key(p) == _key(vtt))
        raw = reader.read(vtt)
        anon = anonymise(raw, assign_roles(raw), vocab)
        with workspace.run_folder() as folder:
            media = extractor.extract(video, folder)
            spans = tuple((g.start, g.end) for g in anon.segments if g.role.kind is RoleKind.TEACHER)
            a = audio.analyse(media.audio_path, spans)
            v = frames.analyse(media.frames)
        t = compute_transcript_metrics(anon, media.duration, s.teacher_silence_min_seconds)
        results = (voice_energy(a), face_visible(v), background(v), lighting(v),
                   teacher_presence(t), sound_and_connection(t))
        cells = " ".join(f"{r.score if r.score is not None else '-':>3}" for r in results)
        score = rate(results).score
        print(f"{vtt.parent.name + '/' + _key(vtt):24s} {cells}   {score:.2f}")


if __name__ == "__main__":
    main(Path(sys.argv[1]) if len(sys.argv) > 1 else Path("data"))
