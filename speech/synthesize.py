"""Voice mixed sentences with Supertonic 3 (offline after the first download).

Runs in its own environment:  .venv-tts/bin/python speech/synthesize.py texts.jsonl folder [--method splice]

texts.jsonl: one {"id", "text"} per line. Writes folder/<id>.wav and folder/list.jsonl. Can be resumed.
Methods: ro / ru = the whole sentence with that language's pronunciation; splice = every run of
Cyrillic words with Russian pronunciation, the rest with Romanian, same voice.
"""
import argparse
import json
import random
import re
from pathlib import Path

import numpy as np
import soundfile as sf
from supertonic import TTS

VOICES = [f"{g}{i}" for g in "FM" for i in range(1, 6)]
RATE = 44100


def runs(text):
    """[(language, piece)]: neighbouring words of one alphabet together."""
    out = []
    for word in text.split():
        lang = "ru" if re.search("[а-яё]", word, re.I) else "ro"
        if out and out[-1][0] == lang:
            out[-1][1].append(word)
        else:
            out.append((lang, [word]))
    return [(lang, " ".join(words)) for lang, words in out]


def trim(wave, keep=0.03):
    loud = np.flatnonzero(np.abs(wave) > 0.01)
    pad = int(keep * RATE)
    return wave[max(0, loud[0] - pad):loud[-1] + pad] if len(loud) else wave[:0]


def say(tts, text, voice, speed, method):
    style = tts.get_voice_style(voice_name=voice)
    speak = lambda t, lang: np.asarray(tts.synthesize(t, voice_style=style, lang=lang, speed=speed)[0]).squeeze()
    if method != "splice":
        return speak(text, method)
    parts = [trim(speak(t, lang)) for lang, t in runs(text)]
    gap = np.zeros(int(0.04 * RATE), np.float32)
    return np.concatenate([x for p in parts for x in (p, gap)])


def main():
    p = argparse.ArgumentParser()
    p.add_argument("texts", type=Path)
    p.add_argument("folder", type=Path)
    p.add_argument("--method", choices=["ro", "ru", "splice"], default="splice")
    a = p.parse_args()
    a.folder.mkdir(parents=True, exist_ok=True)
    tts = TTS(auto_download=True)
    rows = [json.loads(x) for x in a.texts.read_text(encoding="utf-8").splitlines()]
    with open(a.folder / "list.jsonl", "w", encoding="utf-8") as f:
        for n, r in enumerate(rows):
            pick = random.Random(r["id"])  # the same sentence always gets the same voice
            voice, speed = pick.choice(VOICES), round(pick.uniform(0.95, 1.25), 2)
            wav = a.folder / f"{r['id']}.wav"
            if not wav.exists():
                sf.write(wav, say(tts, r["text"], voice, speed, a.method), RATE)
            f.write(json.dumps({**r, "file": wav.name, "voice": voice, "speed": speed}, ensure_ascii=False) + "\n")
            if n % 100 == 99:
                print(n + 1, "of", len(rows), flush=True)


if __name__ == "__main__":
    main()
