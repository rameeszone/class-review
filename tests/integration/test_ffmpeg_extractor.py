"""FFmpeg extractor on synthetic media generated here (test pattern + tone). Never uses data/."""

import shutil
import subprocess
from pathlib import Path

import pytest

from app.adapters.media.ffmpeg_extractor import FfmpegMediaExtractor
from app.application.ports import MediaError

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(shutil.which("ffmpeg") is None or shutil.which("ffprobe") is None,
                       reason="FFmpeg not installed"),
]

VIDEO = ["-f", "lavfi", "-i", "testsrc=size=320x240:rate=10"]
AUDIO = ["-f", "lavfi", "-i", "sine=frequency=440:sample_rate=48000"]


def _make(path: Path, *inputs: str, seconds: int = 65) -> Path:
    subprocess.run(
        ["ffmpeg", "-v", "error", "-y", *inputs, "-t", str(seconds), "-c:v", "libx264", "-g", "10",
         "-pix_fmt", "yuv420p", "-c:a", "aac", str(path)],
        check=True, capture_output=True,
    )
    return path


@pytest.fixture(scope="module")
def media(tmp_path_factory) -> dict[str, Path]:
    d = tmp_path_factory.mktemp("media")
    corrupt = d / "corrupt.mp4"
    corrupt.write_bytes(b"\x00not a video\x00" * 1000)
    return {
        "full": _make(d / "full.mp4", *VIDEO, *AUDIO),
        "video_only": _make(d / "video_only.mp4", *VIDEO),
        "audio_only": _make(d / "audio_only.mp4", *AUDIO),
        "corrupt": corrupt,
    }


def test_full_recording_gives_audio_and_frames_every_interval(media, tmp_path):
    result = FfmpegMediaExtractor(frame_interval=30, frame_width=160).extract(media["full"], tmp_path)
    assert result.has_audio and result.has_video and result.problems == ()
    assert result.duration == pytest.approx(65, abs=0.5)
    assert result.audio_path is not None and result.audio_path.stat().st_size > 0
    assert [f.timestamp for f in result.frames] == [0, 30, 60]
    assert all(f.path.exists() for f in result.frames)


def test_wav_is_16khz_mono(media, tmp_path):
    import wave

    result = FfmpegMediaExtractor().extract(media["full"], tmp_path)
    with wave.open(str(result.audio_path)) as w:
        assert (w.getframerate(), w.getnchannels()) == (16000, 1)


def test_video_without_audio_is_reported_not_fatal(media, tmp_path):
    result = FfmpegMediaExtractor().extract(media["video_only"], tmp_path)
    assert result.has_video and not result.has_audio and result.audio_path is None
    assert "no audio stream" in result.problems


def test_audio_without_video_is_reported_not_fatal(media, tmp_path):
    result = FfmpegMediaExtractor().extract(media["audio_only"], tmp_path)
    assert result.has_audio and not result.has_video and result.frames == ()
    assert "no video stream" in result.problems


def test_unreadable_file_raises_a_clear_error_without_the_path(media, tmp_path):
    with pytest.raises(MediaError) as err:
        FfmpegMediaExtractor().extract(media["corrupt"], tmp_path)
    assert "corrupt" not in str(err.value) and str(tmp_path) not in str(err.value)
