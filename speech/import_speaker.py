"""Match one person's recordings to the texts by listening to them, then copy them to records/.

    .venv/bin/python -m speech.import_speaker p02 ~/Downloads/Gmail           only show the match
    .venv/bin/python -m speech.import_speaker p02 ~/Downloads/Gmail --copy    copy as well

File names either contain the phrase code (P03_CARD-07.m4a) or sort in recording order. Either way
every file is checked by listening. Skipped and repeated phrases are found automatically.
"""
import argparse
import csv
import re
import shutil
from difflib import SequenceMatcher
from pathlib import Path

import numpy as np

from router.common import RECORDING_FILE
from speech.audio import load_audio
from speech.compare_records import sound
from speech.models import RATE, Speech

RECORDS = Path("records")
MIN_MATCH = 0.45  # pairs below this similarity are never accepted
TYPES = {".m4a", ".aac", ".mp3", ".wav", ".ogg", ".oga", ".opus"}


def phrases():
    """(code, department, text) for all 136 texts."""
    md = RECORDING_FILE.read_text(encoding="utf-8")
    rows = [(f"{d}-{n}", d, t) for d, n, t in re.findall(r"^- \*\*([A-Z]+)-(\d+)\*\* (.+)$", md, re.M)]
    return rows + [(f"LONG-{n}", d, t) for n, d, t in re.findall(r"^\*\*LONG-(\d+)\*\* \(([A-Z]+)\)\n(.+)$", md, re.M)]


def align(sim):
    """Best in-order pairing of files (rows) and phrases (columns). Either side may be skipped."""
    n, m = sim.shape
    best, step = np.zeros((n + 1, m + 1)), np.zeros((n + 1, m + 1), int)
    for i in range(1, n + 1):
        for j in range(1, m + 1):
            s = sim[i - 1, j - 1]
            options = (best[i - 1, j], best[i, j - 1], best[i - 1, j - 1] + s if s >= MIN_MATCH else -1)
            step[i, j] = int(np.argmax(options))
            best[i, j] = options[step[i, j]]
    pairs, i, j = {}, n, m
    while i and j:
        if step[i, j] == 2:
            i, j = i - 1, j - 1
            pairs[i] = j
        elif step[i, j] == 0:
            i -= 1
        else:
            j -= 1
    return pairs


def main():
    p = argparse.ArgumentParser()
    p.add_argument("speaker")
    p.add_argument("folder", type=Path)
    p.add_argument("--set", default="train", choices=["train", "validation"])
    p.add_argument("--copy", action="store_true")
    a = p.parse_args()
    texts = phrases()
    place = {code: j for j, (code, *_) in enumerate(texts)}
    files = sorted(f for f in a.folder.expanduser().iterdir() if f.suffix.lower() in TYPES)
    codes = [m[0].upper() if (m := re.search(r"[A-Za-z]+-\d\d", f.stem)) else None for f in files]
    named = all(c in place for c in codes) and len(set(codes)) == len(codes)
    if named:
        files = [f for _, f in sorted(zip(codes, files), key=lambda cf: place[cf[0]])]
        codes = sorted(codes, key=place.get)
    print("order taken from", "phrase codes in the names" if named else "file names")
    waves = [load_audio(f) for f in files]
    level = [float(np.sqrt((w ** 2).mean())) for w in waves]
    print(f"{len(files)} files, {sum(map(len, waves)) / RATE / 60:.1f} min, loudness {min(level):.3f}-{max(level):.3f}")

    heard = {}
    for name, language in (("frapiz", "ro"), ("whisper", "ru")):  # one hears Romanian well, one Russian
        m = Speech(name)
        heard[name] = [t for i in range(0, len(waves), 8) for t in m.transcribe(waves[i:i + 8], language)[0]]
        del m
    want = [sound(t) for *_, t in texts]
    sim = np.array([[max(SequenceMatcher(None, sound(h[i]), w, autojunk=False).ratio() for h in heard.values())
                     for w in want] for i in range(len(files))])
    pairs = align(sim)
    print(f"{len(pairs)} files matched, {sum(pairs.get(i) == i for i in range(len(files)))} at the expected position")
    if named:
        wrong = [f"{files[i].name} sounds like {texts[j][0]}" for i, j in pairs.items() if codes[i] != texts[j][0]]
        print("names that do not match what is said:", wrong or "none")
    for j in sorted(set(range(len(texts))) - set(pairs.values())):
        print("  MISSING", texts[j][0], texts[j][2][:90])
    for i in sorted(set(range(len(files))) - set(pairs)):
        print(f"  UNUSED {files[i].name} ({len(waves[i]) / RATE:.1f} s): {heard['frapiz'][i][:60]} | {heard['whisper'][i][:60]}")
    for i, j in sorted(pairs.items()):
        if sim[i, j] < 0.6 or sim[i].argmax() != j:
            print(f"  CHECK {files[i].name} = {texts[j][0]} ({sim[i, j]:.2f}, closest {texts[sim[i].argmax()][0]} {sim[i].max():.2f})"
                  f"\n     text  {texts[j][2][:100]}\n     heard {heard['frapiz'][i][:100]} | {heard['whisper'][i][:100]}")
    if not a.copy:
        return
    labels = RECORDS / "labels.csv"
    with open(labels, encoding="utf-8") as f:
        old = list(csv.DictReader(f))
    if any(r["speaker"] == a.speaker for r in old):
        raise SystemExit(f"{a.speaker} is already in {labels}")
    new = []
    for i, j in sorted(pairs.items()):
        code, department, text = texts[j]
        target = RECORDS / f"{a.speaker}_{code}{files[i].suffix.lower()}"
        if target.exists():
            raise SystemExit(f"{target} already exists")
        shutil.copy2(files[i], target)
        new.append({"file": target.name, "speaker": a.speaker, "set": a.set, "form": "mixed",
                    "department": department, "text": text, "original": files[i].name})
    with open(labels, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, list(old[0]))
        w.writeheader()
        w.writerows(old + new)
    print(f"copied {len(new)} files, {len(old) + len(new)} recordings in total")


if __name__ == "__main__":
    main()
