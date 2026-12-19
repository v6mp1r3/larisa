"""Run with: .venv/bin/python -m pytest speech -q      (needs the recordings in records/)"""
import socket
import wave

import numpy as np
import pytest

from speech.audio import load_audio
from speech.models import RATE
from speech.transcribe import MAX_PART, split, transcribe


@pytest.fixture(autouse=True)
def no_network(monkeypatch):
    def blocked(*args, **kwargs):
        raise AssertionError("speech-to-text tried to use the network")

    monkeypatch.setattr(socket.socket, "connect", blocked)


def save(path, samples):
    with wave.open(str(path), "wb") as f:
        f.setnchannels(1), f.setsampwidth(2), f.setframerate(RATE)
        f.writeframes((np.clip(samples, -1, 1) * 32767).astype("<i2").tobytes())
    return path


@pytest.mark.parametrize("seconds,noise", [(3, 0.0), (3, 0.001), (0, 0.0)])
def test_silence_gives_no_text(tmp_path, seconds, noise):
    samples = np.random.default_rng(0).normal(0, noise, seconds * RATE)
    r = transcribe(save(tmp_path / "quiet.wav", samples))
    assert r["text"] == r["also"] == ""


def test_long_audio_is_cut_without_losing_anything():
    x = np.random.default_rng(0).normal(0, 0.1, 70 * RATE).astype(np.float32)
    parts = split(x)
    assert all(len(p) <= MAX_PART for p in parts) and np.array_equal(np.concatenate(parts), x)


def test_real_recording():
    r = transcribe("records/p01_CARD-01.aac")
    assert "blocat" in r["text"] and "magazin" in r["text"] and r["also"]


def test_a_minute_of_speech(tmp_path):
    joined = np.concatenate([load_audio(f"records/p02_LONG-0{i}.m4a") for i in (1, 2, 3, 4)])
    r = transcribe(save(tmp_path / "long.wav", joined))
    assert len(joined) > 60 * RATE and len(r["text"].split()) > 120
