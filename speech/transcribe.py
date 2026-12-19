"""transcribe(wav_path): what did the person say? Offline, two models.

    .venv/bin/python -m speech.transcribe records/p01_CARD-01.aac

FraPiz hears the Romanian well. Parakeet writes the Russian words in Cyrillic. polish() merges them
into one readable text, and route() uses that text together with the Parakeet one.
"""
import sys
import threading
import time

import numpy as np

from speech.audio import load_audio
from speech.models import RATE, Speech
from speech.polish import polish

MAX_PART = 28 * RATE  # the models handle at most 30 seconds at once
QUIET = 0.005  # loudness of the loudest half second; our recordings are far above this
_lock = threading.Lock()  # one recording at a time on the GPU
_models = {}


def load():
    """Load both models once. Call at start-up so the first recording is not slow."""
    with _lock:
        for name in ("frapiz", "parakeet"):
            if name not in _models:
                _models[name] = Speech(name)
                _models[name].transcribe([np.zeros(RATE, np.float32)])


def is_silent(wave):
    step = RATE // 2
    parts = [wave[i:i + step] for i in range(0, max(1, len(wave)), step)]
    return max((float(np.sqrt((p ** 2).mean())) for p in parts if len(p)), default=0.0) < QUIET


def split(wave):
    """Cut long audio at the quietest moment in the last 5 seconds of each part."""
    parts = []
    while len(wave) > MAX_PART:
        step = RATE // 10
        start = MAX_PART - 5 * RATE
        levels = [np.abs(wave[i:i + step]).mean() for i in range(start, MAX_PART - step, step)]
        cut = start + int(np.argmin(levels)) * step + step // 2
        parts.append(wave[:cut])
        wave = wave[cut:]
    return parts + [wave]


def transcribe(wav_path) -> dict:
    """{"text", "also", "seconds"}: the merged text, and what Parakeet heard. Both empty for silence."""
    start, wave = time.perf_counter(), load_audio(wav_path)
    text, also = "", ""
    if not is_silent(wave):
        load()
        parts = [p for p in split(wave) if not is_silent(p)]
        with _lock:
            text, also = (" ".join(t for p in parts for t in _models[m].transcribe([p])[0] if t)
                          for m in ("frapiz", "parakeet"))
    return {"text": polish(text, also), "also": also, "seconds": time.perf_counter() - start}


if __name__ == "__main__":
    load()
    for path in sys.argv[1:]:
        print(path, transcribe(path))
