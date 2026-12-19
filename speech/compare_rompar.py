"""Compare the speech models on Moldovan clips from the ROMPAR test set.

    .venv/bin/python -m speech.compare_rompar --limit 16     quick check
    .venv/bin/python -m speech.compare_rompar                all 643 clips
"""
import argparse
import csv
import glob
import io
import os

import librosa
import numpy as np
import pyarrow.parquet as pq
import soundfile as sf

from speech.models import MODELS, RATE, Speech
from speech.score import rompar_errors

CACHE = os.path.expanduser("~/.cache/huggingface/hub/datasets--avramandrei--rompar/snapshots/*/data/test-*.parquet")


def load(limit):
    rows = [r for f in sorted(glob.glob(CACHE)) for r in pq.read_table(f).to_pylist() if r["dialect"] == "moldavian"]
    rows = rows[:limit] if limit else rows
    for r in rows:
        wave, rate = sf.read(io.BytesIO(r.pop("audio")["bytes"]), dtype="float32", always_2d=True)
        wave = wave.mean(1)
        r["wave"] = wave if rate == RATE else librosa.resample(wave, orig_sr=rate, target_sr=RATE)
    return rows


def rate(e, idx):
    return e[idx, 0].sum() / e[idx, 1].sum()


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--limit", type=int)
    p.add_argument("--batch", type=int, default=8)
    p.add_argument("--models", nargs="+", default=list(MODELS))
    a = p.parse_args()
    rows = load(a.limit)
    order = sorted(range(len(rows)), key=lambda i: len(rows[i]["wave"]))  # similar lengths together
    audio = sum(len(r["wave"]) for r in rows) / RATE
    rec = np.array([r["record_id"] for r in rows])
    groups = [np.where(rec == g)[0] for g in np.unique(rec)]
    digits = np.array([any(c.isdigit() for c in r["transcript"]) for r in rows])
    print(f"{len(rows)} clips, {audio / 60:.1f} min, {len(groups)} recordings, {digits.sum()} clips with digits")

    texts, errs = {}, {}
    for name in a.models:
        m, out, seconds = Speech(name), [None] * len(rows), 0.0
        m.transcribe([rows[0]["wave"]])  # warm up
        for s in range(0, len(order), a.batch):
            idx = order[s:s + a.batch]
            got, t = m.transcribe([rows[i]["wave"] for i in idx])
            seconds += t
            for i, g in zip(idx, got):
                out[i] = g
        texts[name], errs[name] = out, np.array([rompar_errors(r["transcript"], h) for r, h in zip(rows, out)])
        e, rng, every = errs[name], np.random.default_rng(0), np.arange(len(rows))
        boot = [rate(e, np.concatenate([groups[j] for j in rng.integers(len(groups), size=len(groups))])) for _ in range(2000)]
        lo, hi = np.percentile(boot, [2.5, 97.5])
        print(f"{name:9} WER {rate(e, every):.1%} (95% range {lo:.1%}-{hi:.1%}) | CER {e[:, 2].sum() / e[:, 3].sum():.1%} | "
              f"no-digit clips {rate(e, np.where(~digits)[0]):.1%} | perfect clips {(e[:, 0] == 0).mean():.0%} | "
              f"worst clip {(e[:, 0] / e[:, 1]).max():.1f}x | speed {seconds / audio:.3f}", flush=True)
        del m

    os.makedirs("out", exist_ok=True)
    with open("out/rompar_transcripts.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["record_id", "seconds", "reference", *texts])
        for i, r in enumerate(rows):
            w.writerow([r["record_id"], round(len(r["wave"]) / RATE, 1), r["transcript"], *(t[i] for t in texts.values())])
    for i in range(0, len(rows), max(1, len(rows) // 6)):
        print("\nREF      ", rows[i]["transcript"][:150])
        for n in texts:
            print(f"{n:9}", texts[n][i][:150])


if __name__ == "__main__":
    main()
