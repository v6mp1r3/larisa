"""transcribe(wav_path): what did the person say? Offline.

    .venv/bin/python -m speech.transcribe records/p01_CARD-01.aac

Best version: two Whisper models trained by us write together (speech/joint.py).
If their files are missing: FraPiz, Parakeet and, if present, our first trained Whisper, merged by
speech/polish.py. Then route() should also get the second transcript in "also".
"""
import sys
import threading
import time

import numpy as np

from speech import joint
from speech.audio import load_audio
from speech.models import ADAPTER, RATE, Speech
from speech.polish import combine, polish

MAX_PART = 28 * RATE  # the models handle at most 30 seconds at once
QUIET = 0.005  # loudness of the loudest half second; our recordings are far above this
NAMES = ("joint",) if joint.available() else (
    ("frapiz", "parakeet", "mixed") if (ADAPTER / "adapter_model.safetensors").exists() else ("frapiz", "parakeet"))
_lock = threading.Lock()  # one recording at a time on the GPU
_models = {}


def load():
    """Load the models once. Call at start-up so the first recording is not slow."""
    with _lock:
        for name in NAMES:
            if name not in _models:
                _models[name] = joint.JointSpeech() if name == "joint" else Speech(name)
                _models[name].transcribe([np.zeros(RATE, np.float32)])


def is_silent(wave):
    step = RATE // 2
    parts = [wave[i:i + step] for i in range(0, max(1, len(wave)), step)]
    return max((float(np.sqrt((p ** 2).mean())) for p in parts if len(p)), default=0.0) < QUIET


def is_stuck(text):
    """Whisper sometimes repeats one word or syllable forever."""
    words = text.lower().split()
    return any(len(set(words[i:i + 6])) == 1 for i in range(len(words) - 5))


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


def write_together(parts):
    """Both models together. If they get stuck on one word, each gets a try alone."""
    texts = []
    for part in parts:
        for only in (None, "A", "B"):
            text = _models["joint"].transcribe([part], only)[0][0]
            if not is_stuck(text):
                break
        texts.append("" if is_stuck(text) else text)
    return " ".join(t for t in texts if t)


def transcribe(wav_path) -> dict:
    """{"text", "also", "seconds"}: the readable text and, for the older setup, a second transcript for route()."""
    start, wave = time.perf_counter(), load_audio(wav_path)
    text = also = ""
    if not is_silent(wave):
        load()
        parts = [p for p in split(wave) if not is_silent(p)]
        if NAMES == ("joint",):
            with _lock:
                text = write_together(parts)
            return {"text": text[:1].upper() + text[1:], "also": "", "seconds": time.perf_counter() - start}
        with _lock:
            heard = {m: " ".join(t for p in parts for t in _models[m].transcribe([p])[0] if t) for m in NAMES}
        whisper = heard.get("mixed", "")
        if whisper and not is_stuck(whisper):
            text, also = combine(heard["frapiz"], whisper, heard["parakeet"]), whisper
        else:
            text, also = polish(heard["frapiz"], heard["parakeet"]), heard["parakeet"]
    return {"text": text, "also": also, "seconds": time.perf_counter() - start}


if __name__ == "__main__":
    load()
    for path in sys.argv[1:]:
        print(path, transcribe(path))
