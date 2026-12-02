"""Audio analyser on synthetic WAVs generated here (tones and silence). Never uses data/."""

import wave

import numpy as np
import pytest

from app.adapters.audio.audio_analyser import NumpyAudioAnalyser

RATE = 16000


def _wav(path, parts):
    """parts: list of (seconds, amplitude 0..1); amplitude 0 = silence."""
    t = np.arange(RATE) / RATE
    chunks = []
    for seconds, amp in parts:
        for _ in range(seconds):
            chunks.append(amp * np.sin(2 * np.pi * 220 * t))
    data = (np.concatenate(chunks) * 32767).astype(np.int16)
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(RATE)
        w.writeframes(data.tobytes())
    return path


def test_silence_share_and_longest_silence(tmp_path):
    path = _wav(tmp_path / "a.wav", [(10, 0.5), (20, 0.0), (5, 0.5), (5, 0.0)])
    m = NumpyAudioAnalyser().analyse(path, ())
    assert m.duration == 40
    assert m.silence_ratio == pytest.approx(25 / 40)
    assert (m.longest_silence.start, m.longest_silence.seconds) == (10, 20)
    assert not m.teacher_only


def test_teacher_loudness_uses_only_teacher_spans(tmp_path):
    # teacher loud (0..10 s), a quiet student (10..20 s)
    path = _wav(tmp_path / "b.wav", [(10, 0.5), (10, 0.05)])
    teacher = NumpyAudioAnalyser().analyse(path, ((0.0, 10.0),))
    everyone = NumpyAudioAnalyser().analyse(path, ())
    assert teacher.teacher_only and teacher.teacher_seconds == 10
    # a sine of amplitude 0.5 is about -9 dBFS RMS
    assert teacher.teacher_loudness_db == pytest.approx(-9.0, abs=0.2)
    assert everyone.teacher_loudness_db < teacher.teacher_loudness_db


def test_steady_tone_has_almost_no_variation(tmp_path):
    path = _wav(tmp_path / "c.wav", [(8, 0.3)])
    assert NumpyAudioAnalyser().analyse(path, ((0.0, 8.0),)).teacher_variation_db < 0.1


def test_rejects_non_mono_16bit(tmp_path):
    path = tmp_path / "stereo.wav"
    with wave.open(str(path), "wb") as w:
        w.setnchannels(2)
        w.setsampwidth(2)
        w.setframerate(RATE)
        w.writeframes(b"\x00" * 400)
    with pytest.raises(ValueError):
        NumpyAudioAnalyser().analyse(path, ())


def test_whisper_adapter_reads_the_wav_as_float_samples(tmp_path):
    from app.adapters.transcript.whisper_transcriber import load_wav

    samples = load_wav(_wav(tmp_path / "w.wav", [(1, 0.5)]))
    assert samples.dtype == np.float32 and samples.shape == (16000,)
    assert abs(float(samples.max()) - 0.5) < 0.01
