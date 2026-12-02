"""Local speech recognition with faster-whisper (implements ports.Transcriber; D7, D18). Runs on this
server only: the audio never leaves it. English, int8 on CPU, voice-activity filter (skips silence),
greedy decoding for speed. The result has no speaker names (Zoom's .vtt is better when available).

The 16 kHz mono WAV from the media extractor is read here and passed as samples, so faster-whisper's own
decoder (PyAV) is not used: a PyAV release removed a parameter faster-whisper passes (found in B12).
"""

from __future__ import annotations

import wave
from pathlib import Path

import numpy as np

from app.domain.models import Segment, Transcript, TranscriptSource


def load_wav(path: Path) -> np.ndarray:
    """16-bit mono WAV -> float32 samples in -1..1 (what faster-whisper expects at 16 kHz)."""
    with wave.open(str(path)) as w:
        if w.getsampwidth() != 2 or w.getnchannels() != 1 or w.getframerate() != 16000:
            raise ValueError("expected 16 kHz 16-bit mono WAV (as produced by the media extractor)")
        return np.frombuffer(w.readframes(w.getnframes()), dtype=np.int16).astype(np.float32) / 32768.0


class WhisperTranscriber:
    def __init__(self, model: str, cpu_threads: int = 0) -> None:
        self._model_name = model  # a model name, or a local folder with the converted model
        self._threads = cpu_threads
        self._model = None  # loaded on first use (only when no .vtt is uploaded)

    def transcribe(self, audio_path: Path) -> Transcript:
        from faster_whisper import WhisperModel  # heavy import, only when needed

        if self._model is None:
            self._model = WhisperModel(self._model_name, device="cpu", compute_type="int8",
                                       cpu_threads=self._threads)
        segments, _info = self._model.transcribe(load_wav(audio_path), language="en", vad_filter=True,
                                                 beam_size=1)
        return Transcript(
            segments=tuple(Segment(float(s.start), float(s.end), None, s.text.strip())
                           for s in segments if s.text.strip()),
            source=TranscriptSource.ASR,
        )
