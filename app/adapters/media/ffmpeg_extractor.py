"""FFmpeg-based media extraction (implements ports.MediaExtractor). Runs locally only.

- ffprobe: duration and which streams exist.
- Audio: 16 kHz mono WAV (what the audio analysis and Whisper expect).
- Frames: one every `frame_interval` seconds, scaled to `frame_width` px, decoding keyframes only for
  speed (a timestamp is accurate to the keyframe gap, a few seconds in Zoom recordings). Saved as PNG:
  JPEG colours differ between FFmpeg versions (measured: 9.0 on Windows vs 7.1 in the Docker image),
  which shifted the background colour histogram; PNG frames are identical on both.
A missing or broken audio/video stream is reported in `problems`, not raised: the affected criteria
become "not assessable". Error messages never include file paths (uploaded names may contain names).
"""

from __future__ import annotations

import json
import subprocess
from pathlib import Path

from app.application.ports import ExtractedMedia, Frame, MediaError


class FfmpegMediaExtractor:
    def __init__(
        self,
        frame_interval: float = 30.0,
        frame_width: int = 640,
        timeout_seconds: int = 1800,
        ffmpeg: str = "ffmpeg",
        ffprobe: str = "ffprobe",
    ) -> None:
        self._interval = frame_interval
        self._width = frame_width
        self._timeout = timeout_seconds
        self._ffmpeg = ffmpeg
        self._ffprobe = ffprobe

    def extract(self, video_path: Path, out_dir: Path) -> ExtractedMedia:
        duration, has_audio, has_video = self._probe(video_path)
        problems: list[str] = []

        audio_path = None
        if has_audio:
            audio_path = out_dir / "audio.wav"
            if not self._run([self._ffmpeg, "-nostdin", "-v", "error", "-y", "-i", str(video_path),
                              "-vn", "-ac", "1", "-ar", "16000", str(audio_path)]):
                problems.append("audio extraction failed")
                audio_path = None
        else:
            problems.append("no audio stream")

        frames: tuple[Frame, ...] = ()
        if has_video:
            frame_dir = out_dir / "frames"
            frame_dir.mkdir(parents=True, exist_ok=True)
            # round=down: frame k is the last keyframe at or before k * interval (matches its timestamp,
            # and eof_action=pass keeps the last frame instead of dropping the final partial interval).
            vf = f"fps=1/{self._interval}:round=down:eof_action=pass,scale={self._width}:-2"
            ok = self._run([self._ffmpeg, "-nostdin", "-v", "error", "-y", "-skip_frame", "nokey",
                            "-i", str(video_path), "-vf", vf,
                            "-fps_mode", "vfr", str(frame_dir / "%05d.png")])
            files = sorted(frame_dir.glob("*.png"))
            frames = tuple(Frame(timestamp=i * self._interval, path=p) for i, p in enumerate(files))
            if not ok or not frames:
                problems.append("frame extraction failed")
        else:
            problems.append("no video stream")

        return ExtractedMedia(
            duration=duration,
            has_audio=audio_path is not None,
            has_video=bool(frames),
            audio_path=audio_path,
            frames=frames,
            problems=tuple(problems),
        )

    def _probe(self, path: Path) -> tuple[float, bool, bool]:
        try:
            out = subprocess.run(
                [self._ffprobe, "-v", "error", "-print_format", "json", "-show_format", "-show_streams",
                 str(path)],
                capture_output=True, text=True, timeout=120, check=True,
            ).stdout
            info = json.loads(out)
        except (subprocess.SubprocessError, json.JSONDecodeError, OSError) as exc:
            raise MediaError("The file could not be read as a video or audio recording.") from exc

        kinds = {s.get("codec_type") for s in info.get("streams", [])}
        has_audio, has_video = "audio" in kinds, "video" in kinds
        if not (has_audio or has_video):
            raise MediaError("The file has no audio or video stream.")
        durations = [info.get("format", {}).get("duration")] + [s.get("duration") for s in info["streams"]]
        duration = max((float(d) for d in durations if d not in (None, "N/A")), default=0.0)
        return duration, has_audio, has_video

    def _run(self, cmd: list[str]) -> bool:
        try:
            subprocess.run(cmd, capture_output=True, timeout=self._timeout, check=True)
            return True
        except (subprocess.SubprocessError, OSError):
            return False
