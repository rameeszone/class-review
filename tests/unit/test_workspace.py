import os
import time

import pytest

from app.adapters.workspace import PREFIX, TempWorkspace


def test_run_folder_is_deleted_after_use(tmp_path):
    ws = TempWorkspace(tmp_path)
    with ws.run_folder() as folder:
        (folder / "audio.wav").write_bytes(b"x")
        assert folder.exists()
    assert not folder.exists()


def test_run_folder_is_deleted_when_the_analysis_fails(tmp_path):
    ws = TempWorkspace(tmp_path)
    with pytest.raises(RuntimeError), ws.run_folder() as folder:
        (folder / "frame.jpg").write_bytes(b"x")
        raise RuntimeError("analysis failed")
    assert not folder.exists()


def test_sweep_removes_only_old_run_folders(tmp_path):
    old = tmp_path / f"{PREFIX}old"
    fresh = tmp_path / f"{PREFIX}fresh"
    other = tmp_path / "not-ours"
    for d in (old, fresh, other):
        d.mkdir()
    eight_hours_ago = time.time() - 8 * 3600
    os.utime(old, (eight_hours_ago, eight_hours_ago))
    os.utime(other, (eight_hours_ago, eight_hours_ago))

    assert TempWorkspace(tmp_path).sweep_stale(max_age_hours=6) == 1
    assert not old.exists() and fresh.exists() and other.exists()
