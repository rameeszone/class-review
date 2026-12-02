"""Loudness and silence from a 16 kHz mono WAV (implements ports.AudioAnalyser). numpy + stdlib only.

The WAV is read one second at a time, so a long class does not need to fit in memory.
Loudness is RMS in dBFS over 250 ms windows. Teacher loudness uses only windows inside the teacher's
transcript timings, so students and silence do not dilute it (step 1: quieter teachers sat in the
weaker classes). Variation within an utterance is a monotony hint. Absolute levels depend on the
teacher's microphone gain, so they are hints, not verdicts.
"""

from __future__ import annotations

import statistics
import wave
from pathlib import Path

import numpy as np

from app.domain.metrics import AudioMetrics, Span

_WINDOW = 0.25  # seconds


def _db(samples: np.ndarray) -> float:
    rms = float(np.sqrt(np.mean(np.square(samples, dtype=np.float64)))) if samples.size else 0.0
    return float(20 * np.log10(rms / 32768)) if rms > 0 else -100.0  # plain float, not numpy


class NumpyAudioAnalyser:
    def __init__(self, silence_db: float = -45.0) -> None:
        self._silence_db = silence_db

    def analyse(self, audio_path: Path, teacher_spans: tuple[tuple[float, float], ...]) -> AudioMetrics:
        windows = self._window_levels(audio_path)  # dB per 250 ms window
        per_second = [max(windows[i:i + 4]) for i in range(0, len(windows), 4)]
        silent = [db <= self._silence_db for db in per_second]

        longest: Span | None = None
        run = 0
        for i, quiet in enumerate([*silent, False]):
            if quiet:
                run += 1
                continue
            if run and (longest is None or run > longest.seconds):
                longest = Span(start=float(i - run), seconds=float(run))
            run = 0

        teacher_only = bool(teacher_spans)
        spans = teacher_spans or ((0.0, len(windows) * _WINDOW),)
        voiced_all: list[float] = []
        variations: list[float] = []
        for start, end in spans:
            voiced = [db for db in windows[int(start / _WINDOW):int(end / _WINDOW)] if db > self._silence_db]
            voiced_all.extend(voiced)
            if len(voiced) >= 4:
                variations.append(statistics.pstdev(voiced))

        return AudioMetrics(
            duration=len(windows) * _WINDOW,
            silence_ratio=sum(silent) / len(silent) if silent else 0.0,
            longest_silence=longest,
            teacher_loudness_db=statistics.median(voiced_all) if voiced_all else None,
            teacher_variation_db=statistics.median(variations) if variations else None,
            teacher_seconds=len(voiced_all) * _WINDOW,
            teacher_only=teacher_only,
        )

    @staticmethod
    def _window_levels(path: Path) -> list[float]:
        levels: list[float] = []
        with wave.open(str(path)) as w:
            if w.getsampwidth() != 2 or w.getnchannels() != 1:
                raise ValueError("expected 16-bit mono WAV (as produced by the media extractor)")
            per_window = int(w.getframerate() * _WINDOW)
            while chunk := w.readframes(per_window * 4):
                samples = np.frombuffer(chunk, dtype=np.int16)
                for i in range(0, samples.size, per_window):
                    levels.append(_db(samples[i:i + per_window]))
        return levels
