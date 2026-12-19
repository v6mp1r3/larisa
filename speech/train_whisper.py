"""Teach Whisper to write mixed Romanian-Russian speech. Runs on a Mac or on Colab.

    .venv/bin/python -m speech.train_whisper check     fair test: unseen voice AND unseen phrases
    .venv/bin/python -m speech.train_whisper final     train on all training voices and save

Only the decoder (the half that writes) is trained, with small LoRA layers. The encoder (the half
that hears) stays frozen, so its output is computed once per recording and kept in out/encoder/.

Training data: our recordings marked "train", synthetic mixed and Russian sentences (synthetic/),
and plain Romanian from Romania (ROMPAR) so the model does not forget it. The language is always
set to "ro": the model learns to write Russian words in Cyrillic under that setting.
"""
import argparse
import csv
import glob
import hashlib
import io
import json
import os
import random
import time
from pathlib import Path

import numpy as np
import torch

from speech.audio import load_audio
from speech.compare_records import russian_hits
from speech.models import MODELS, RATE
from speech.score import clean, errors, rompar_errors

CACHE = Path("out/encoder")
ADAPTER = Path("speech/whisper-mixed")
ROMPAR = "~/.cache/huggingface/hub/datasets--avramandrei--rompar/snapshots/*/data/test-*.parquet"
DEVICE = "cuda" if torch.cuda.is_available() else "mps" if torch.backends.mps.is_available() else "cpu"


def load_whisper(dtype=torch.float32):
    from transformers import WhisperForConditionalGeneration, WhisperProcessor

    processor = WhisperProcessor.from_pretrained(MODELS["whisper"])
    return processor, WhisperForConditionalGeneration.from_pretrained(MODELS["whisper"], dtype=dtype).to(DEVICE)


# ---------- data: {"key", "source", "text", "wave": function returning 16 kHz audio} ----------

def recordings(which):
    with open("records/labels.csv", encoding="utf-8") as f:
        return [{"key": r["file"], "source": r["speaker"], "text": r["text"],
                 "wave": lambda p="records/" + r["file"]: load_audio(p)}
                for r in csv.DictReader(f) if r["set"] == which]


def synthetic(folder):
    path = Path(folder) / "list.jsonl"
    if not path.exists():
        return []
    rows = [json.loads(x) for x in path.read_text(encoding="utf-8").splitlines()]
    return [{"key": f"{folder}/{r['file']}", "source": "synthetic", "text": r["text"],
             "wave": lambda p=str(Path(folder) / r["file"]): load_audio(p)} for r in rows]


def parliament(dialect, limit, seed=0):
    """Complete clips only: no cut-off words and no digits, which Whisper may write in several ways."""
    import librosa
    import pyarrow.parquet as pq
    import soundfile as sf

    rows = []
    for f in sorted(glob.glob(os.path.expanduser(ROMPAR))):
        for n, r in enumerate(pq.read_table(f).to_pylist()):
            t = r["transcript"]
            if r["dialect"] == dialect and "[" not in t and not any(c.isdigit() for c in t) and len(t.split()) > 3:
                def wave(data=r["audio"]["bytes"]):
                    x, rate = sf.read(io.BytesIO(data), dtype="float32", always_2d=True)
                    x = x.mean(1)
                    return x if rate == RATE else librosa.resample(x, orig_sr=rate, target_sr=RATE)
                rows.append({"key": f"rompar-{dialect}-{n}", "source": "parliament", "text": t, "wave": wave})
    random.Random(seed).shuffle(rows)
    return rows[:limit]


def cache_path(item):
    return CACHE / (hashlib.md5(item["key"].encode()).hexdigest() + ".npy")


@torch.inference_mode()
def encode(items, processor, model, batch=8):
    """Run the frozen encoder once per recording."""
    CACHE.mkdir(parents=True, exist_ok=True)
    todo = [i for i in items if not cache_path(i).exists()]
    start = time.time()
    for k in range(0, len(todo), batch):
        part = todo[k:k + batch]
        x = processor([i["wave"]() for i in part], sampling_rate=RATE, return_tensors="pt").input_features
        h = model.model.encoder(x.to(DEVICE, model.dtype)).last_hidden_state.to(torch.float16).cpu().numpy()
        for i, v in zip(part, h):
            np.save(cache_path(i), v)
        if k and k % 400 == 0:
            print(f"  encoded {k} of {len(todo)}, {(time.time() - start) / (k + batch):.2f} s each", flush=True)


def states(items):
    return torch.from_numpy(np.stack([np.load(cache_path(i)) for i in items])).to(DEVICE, torch.float32)


# ---------- training ----------

def labels_for(tokenizer, text):
    start = tokenizer.convert_tokens_to_ids(["<|startoftranscript|>", "<|ro|>", "<|transcribe|>", "<|notimestamps|>"])
    return start + tokenizer(" " + text.strip(), add_special_tokens=False).input_ids + [tokenizer.eos_token_id]


def add_lora(model, rank):
    from peft import LoraConfig, get_peft_model

    return get_peft_model(model, LoraConfig(
        r=rank, lora_alpha=rank, lora_dropout=0.05, bias="none",
        target_modules=r".*decoder\.layers\.\d+\.((self_attn|encoder_attn)\.(q_proj|k_proj|v_proj|out_proj)|fc1|fc2)"))


def train(model, tokenizer, items, steps, rate, batch=8, seed=0, weights=None):
    """weights: how often each source is drawn, so a large source does not drown a small one."""
    rng = random.Random(seed)
    torch.manual_seed(seed)
    by_source = {}
    for i in items:
        by_source.setdefault("recordings" if i["source"].startswith("p0") else i["source"], []).append(i)
    weights = {s: (weights or {}).get(s, 1) for s in by_source}
    params = [p for p in model.parameters() if p.requires_grad]
    optimizer = torch.optim.AdamW(params, lr=rate, weight_decay=0.01)
    warm = max(1, steps // 10)
    schedule = torch.optim.lr_scheduler.LambdaLR(
        optimizer, lambda s: min((s + 1) / warm, max(0.05, (steps - s) / max(1, steps - warm))))
    model.train()
    recent, start = [], time.time()
    for step in range(steps):
        part = [rng.choice(by_source[s]) for s in rng.choices(list(weights), list(weights.values()), k=batch)]
        ids = [labels_for(tokenizer, i["text"]) for i in part]
        longest = max(map(len, ids))
        inputs = torch.tensor([x[:-1] + [tokenizer.eos_token_id] * (longest - len(x)) for x in ids], device=DEVICE)
        target = torch.tensor([[-100] * 3 + x[4:] + [-100] * (longest - len(x)) for x in ids], device=DEVICE)
        out = model(encoder_outputs=(states(part),), decoder_input_ids=inputs)
        loss = torch.nn.functional.cross_entropy(out.logits.transpose(1, 2).float(), target, label_smoothing=0.05)
        loss.backward()
        torch.nn.utils.clip_grad_norm_(params, 1.0)
        optimizer.step(), schedule.step(), optimizer.zero_grad(set_to_none=True)
        recent.append(loss.item())
        if (step + 1) % 50 == 0:
            print(f"  step {step + 1}/{steps}, loss {np.mean(recent[-50:]):.3f}, {(time.time() - start) / (step + 1):.2f} s/step", flush=True)
    model.eval()


@torch.inference_mode()
def write(model, processor, items, batch=8):
    from transformers.modeling_outputs import BaseModelOutput

    out = []
    for k in range(0, len(items), batch):
        part = items[k:k + batch]
        ids = model.generate(encoder_outputs=BaseModelOutput(last_hidden_state=states(part).to(model.dtype)),
                             language="ro", task="transcribe", num_beams=1, do_sample=False, max_new_tokens=120)
        out += [t.strip() for t in processor.batch_decode(ids, skip_special_tokens=True)]
    return out


def set_strength(model, value):
    """0 = original Whisper, 1 = fully trained. Values between blend the two."""
    for module in model.modules():
        if hasattr(module, "lora_A") and getattr(module, "scaling", None):
            module.scaling = {k: value for k in module.scaling}


def measure(items, texts):
    f = rompar_errors if items[0]["source"] == "parliament" else errors
    e = np.array([f(i["text"], t) for i, t in zip(items, texts)]).sum(0)
    k = np.array([russian_hits(i["text"], t) for i, t in zip(items, texts)]).sum(0)
    return {"wrong": e[0], "words": e[1], "char_wrong": e[2], "chars": e[3], "russian_right": k[1], "russian": k[0]}


def show(name, parts):
    s = {k: sum(p[k] for p in parts) for k in parts[0]}
    russian = f", Russian words right {s['russian_right'] / s['russian']:.0%}" if s["russian"] else ""
    print(f"{name:34} words wrong {s['wrong'] / s['words']:.1%}, characters {s['char_wrong'] / s['chars']:.1%}{russian}", flush=True)


def near_copies(items, texts, limit=0.80):
    """Items whose text is almost the same as one of `texts`."""
    from router.common import embed

    return (embed([i["text"] for i in items]) @ embed(list(texts)).T).max(1) >= limit


def main():
    p = argparse.ArgumentParser()
    p.add_argument("mode", choices=["check", "final"])
    p.add_argument("--folds", type=int, default=4)
    p.add_argument("--only-folds", type=int, help="stop after this many folds (quick look)")
    p.add_argument("--steps", type=int, default=400)
    p.add_argument("--rate", type=float, default=1e-4)
    p.add_argument("--rank", type=int, default=16)
    p.add_argument("--strength", type=float, nargs="+", default=[0.0, 0.75, 1.0])
    p.add_argument("--synthetic", nargs="*", default=["synthetic/mixed", "synthetic/russian"])
    p.add_argument("--save", action=argparse.BooleanOptionalAction, default=True, help="check: keep the transcripts in records/")
    a = p.parse_args()

    real, checked = recordings("train"), recordings("validation")
    extra = [i for f in a.synthetic for i in synthetic(f)]
    plain, guard = parliament("romanian", 400), parliament("moldavian", 150)
    items = real + checked + extra + plain + guard
    print(f"{len(real)} recordings to learn from, {len(checked)} to check, {len(extra)} synthetic, {len(plain)} plain Romanian")
    processor, model = load_whisper()
    encode(items, processor, model)
    mix = {"recordings": 3, "synthetic": 2, "parliament": 1}

    if a.mode == "final":
        everything = real + checked + extra + plain
        tuned = add_lora(model, a.rank)
        train(tuned, processor.tokenizer, everything, a.steps, a.rate, weights=mix)
        tuned.save_pretrained(ADAPTER)  # only the small trained layers; speech/models.py adds them to Whisper
        (ADAPTER / "strength.txt").write_text(str(a.strength[-1]))
        print("saved", ADAPTER, round(sum(f.stat().st_size for f in ADAPTER.iterdir()) / 1e6, 1), "MB")
        return

    phrases = sorted({i["text"] for i in checked})
    random.Random(0).shuffle(phrases)
    results = {(s, name): [] for s in a.strength for name in ("voice", "romanian")}
    texts = {s: {} for s in a.strength}
    for fold in range(a.only_folds or a.folds):
        hidden = set(phrases[fold::a.folds])
        learn = [i for i in real if i["text"] not in hidden] + plain
        if extra:
            learn += [i for i, near in zip(extra, near_copies(extra, hidden)) if not near]
        test = [i for i in checked if i["text"] in hidden]
        print(f"fold {fold + 1}: learning from {len(learn)}, checking {len(test)} unseen phrases of an unseen voice")
        tuned = add_lora(model, a.rank)
        train(tuned, processor.tokenizer, learn, a.steps, a.rate, seed=fold, weights=mix)
        for s in a.strength:
            set_strength(tuned, s)
            heard = write(tuned, processor, test)
            texts[s].update({i["key"]: t for i, t in zip(test, heard)})
            results[s, "voice"].append(measure(test, heard))
            show(f"  strength {s}", results[s, "voice"][-1:])
            results[s, "romanian"].append(measure(guard, write(tuned, processor, guard)))
        model = tuned.unload()  # back to the original Whisper for the next fold
        if fold == 0:
            for i in test[:8]:
                print("   said ", i["text"][:110], "\n   wrote", texts[a.strength[-1]][i["key"]][:110])
    print("\nUnseen voice, unseen phrases")
    for s in a.strength:
        show("original Whisper" if s == 0 else f"trained, strength {s}", results[s, "voice"])
    print("Plain Moldovan Romanian (parliament), must not get worse")
    for s in a.strength:
        show("original Whisper" if s == 0 else f"trained, strength {s}", results[s, "romanian"])
    if a.save:
        Path("records/whisper_trained.json").write_text(json.dumps({str(s): t for s, t in texts.items()}, ensure_ascii=False), encoding="utf-8")


if __name__ == "__main__":
    main()
