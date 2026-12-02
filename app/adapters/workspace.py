"""Per-run temp folders (implements ports.Workspace). Data rule: no media outlives its analysis."""

from __future__ import annotations

import shutil
import tempfile
import time
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

PREFIX = "class-review-run-"


class TempWorkspace:
    def __init__(self, base_dir: Path | None = None) -> None:
        self._base = base_dir

    @contextmanager
    def run_folder(self) -> Iterator[Path]:
        """A fresh folder for one analysis; deleted on exit, also when the analysis fails."""
        if self._base is not None:
            self._base.mkdir(parents=True, exist_ok=True)
        folder = Path(tempfile.mkdtemp(prefix=PREFIX, dir=self._base))
        try:
            yield folder
        finally:
            shutil.rmtree(folder, ignore_errors=True)

    def sweep_stale(self, max_age_hours: float) -> int:
        """Delete run folders left behind by a crash. Returns how many were removed."""
        base = self._base or Path(tempfile.gettempdir())
        cutoff = time.time() - max_age_hours * 3600
        removed = 0
        for folder in base.glob(f"{PREFIX}*"):
            if folder.is_dir() and folder.stat().st_mtime < cutoff:
                shutil.rmtree(folder, ignore_errors=True)
                removed += 1
        return removed
