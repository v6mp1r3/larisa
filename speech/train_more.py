"""Deeper training, and ways to let two Whisper models write together.

    python -m speech.train_more check          three rounds, each with another unseen voice
    python -m speech.train_more final          train both models on everything and save them
    python -m speech.train_more check --tiny   a few steps on a few files, to find mistakes early

Differences from train_whisper.py:
- also trains the top 8 of the 32 encoder layers (the lower 24 stay frozen and are computed once)
- trains two models the same way: A from the original Whisper, B from FraPiz
- adds faster and slower copies of our recordings, which sound like other voices
- every voice is the unseen one in one round, each time with another third of the phrases

Both models share one design and one vocabulary, so they can choose every word together ("joint"),
or be averaged into a single model ("average").
"""
import argparse
import copy
import hashlib
import json
import random
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np
import torch

from speech.models import MODELS, RATE
from speech.train_whisper import (DEVICE, labels_for, measure, near_copies, parliament, recordings, set_strength, show,
                                  synthetic)

FROZEN = 24  # encoder layers that are not trained
CACHE = Path("out/encoder24")
OUT = Path("out/more")
BASES = {"A": "whisper", "B": "frapiz"}
VOICES = ("p01", "p02", "p03")


def load(base):
    from transformers import WhisperForConditionalGeneration

    # half precision for the frozen weights: two models and the training must fit in 15 GB on Colab
    kind = torch.float16 if DEVICE == "cuda" else torch.float32
    return WhisperForConditionalGeneration.from_pretrained(MODELS[base], dtype=kind).to(DEVICE).eval()


def other_speeds(items):
    """The same recording played a little slower and faster: lower and higher voices."""
    out = []
    for i in items:
        for speed in (0.88, 1.12):
            def wave(load=i["wave"], speed=speed):
                x = load()
                return np.interp(np.arange(0, len(x) - 1, speed), np.arange(len(x)), x).astype(np.float32)
            out.append({**i, "key": f"{i['key']}@{speed}", "wave": wave})
    return out


# ---------- encoder: lower layers once, upper layers during training ----------

def amp():
    return torch.autocast("cuda", dtype=torch.float16, enabled=DEVICE == "cuda")


def path_of(base, item):
    return CACHE / f"{base}-{hashlib.md5(item['key'].encode()).hexdigest()}.npy"


def features(processor, items):
    with ThreadPoolExecutor(4) as pool:
        waves = list(pool.map(lambda i: i["wave"](), items))
    return processor(waves, sampling_rate=RATE, return_tensors="pt").input_features.to(DEVICE)


@torch.inference_mode()
def lower_layers(base, model, processor, items, batch=8):
    CACHE.mkdir(parents=True, exist_ok=True)
    todo = [i for i in items if not path_of(base, i).exists()]
    encoder = copy.copy(model.model.encoder)  # shallow copy: shares the weights
    encoder._modules = dict(encoder._modules)
    encoder.layers, encoder.layer_norm = encoder.layers[:FROZEN], torch.nn.Identity()
    start = time.time()
    for k in range(0, len(todo), batch):
        part = todo[k:k + batch]
        with amp():
            h = encoder(features(processor, part)).last_hidden_state
        for i, v in zip(part, h.to(torch.float16).cpu().numpy()):
            np.save(path_of(base, i), v)
        if k and k % 400 == 0:
            print(f"  {base}: {k} of {len(todo)}, {(time.time() - start) / (k + batch):.2f} s each", flush=True)


def plain(model):
    """The Whisper model inside a LoRA wrapper."""
    return model.base_model.model if hasattr(model, "peft_config") else model


def upper_layers(model, base, items):
    h = torch.from_numpy(np.stack([np.load(path_of(base, i)) for i in items])).to(DEVICE, torch.float32)
    encoder = plain(model).model.encoder
    for layer in encoder.layers[FROZEN:]:
        h = layer(h, attention_mask=None)
        h = h[0] if isinstance(h, tuple) else h
    return encoder.layer_norm(h)


# ---------- training ----------

def add_lora(model, rank=16):
    from peft import LoraConfig, get_peft_model

    upper = "|".join(str(n) for n in range(FROZEN, 32))
    parts = r"((self_attn|encoder_attn)\.(q_proj|k_proj|v_proj|out_proj)|fc1|fc2)"
    return get_peft_model(model, LoraConfig(r=rank, lora_alpha=rank, lora_dropout=0.05, bias="none",
                                            target_modules=rf".*(decoder\.layers\.\d+|encoder\.layers\.({upper}))\.{parts}"))


def train(model, base, tokenizer, items, steps, rate=1e-4, batch=8, seed=0):
    rng = random.Random(seed)
    torch.manual_seed(seed)
    groups = {}
    for i in items:
        groups.setdefault("recordings" if i["source"] in VOICES else i["source"], []).append(i)
    weights = {s: {"recordings": 3, "synthetic": 2, "parliament": 1}[s] for s in groups}
    params = [p for p in model.parameters() if p.requires_grad]
    optimizer = torch.optim.AdamW(params, lr=rate, weight_decay=0.01)
    scaler = torch.amp.GradScaler("cuda", enabled=DEVICE == "cuda")
    warm = max(1, steps // 10)
    schedule = torch.optim.lr_scheduler.LambdaLR(
        optimizer, lambda s: min((s + 1) / warm, max(0.05, (steps - s) / max(1, steps - warm))))
    model.train()
    recent, start = [], time.time()
    for step in range(steps):
        part = [rng.choice(groups[s]) for s in rng.choices(list(weights), list(weights.values()), k=batch)]
        ids = [labels_for(tokenizer, i["text"]) for i in part]
        longest = max(map(len, ids))
        inputs = torch.tensor([x[:-1] + [tokenizer.eos_token_id] * (longest - len(x)) for x in ids], device=DEVICE)
        target = torch.tensor([[-100] * 3 + x[4:] + [-100] * (longest - len(x)) for x in ids], device=DEVICE)
        with amp():
            logits = model(encoder_outputs=(upper_layers(model, base, part),), decoder_input_ids=inputs).logits
        loss = torch.nn.functional.cross_entropy(logits.transpose(1, 2).float(), target, label_smoothing=0.05)
        scaler.scale(loss).backward()
        scaler.unscale_(optimizer)
        torch.nn.utils.clip_grad_norm_(params, 1.0)
        scaler.step(optimizer)
        scaler.update()
        schedule.step()
        optimizer.zero_grad(set_to_none=True)
        recent.append(loss.item())
        if (step + 1) % 100 == 0 or step + 1 == steps:
            print(f"    step {step + 1}/{steps}, loss {np.mean(recent[-100:]):.3f}, {(time.time() - start) / (step + 1):.2f} s/step", flush=True)
    model.eval()
    if DEVICE == "cuda":
        print(f"    most memory used: {torch.cuda.max_memory_allocated() / 1e9:.1f} GB", flush=True)
        torch.cuda.empty_cache()


# ---------- writing: one model, or two together ----------

class Joint:
    """Adds a second model's opinion about the next word piece."""

    def __init__(self, partner, heard, share):
        self.partner, self.heard, self.share = partner, heard, share

    def __call__(self, ids, scores):
        with amp():
            other = self.partner(encoder_outputs=(self.heard,), decoder_input_ids=ids).logits[:, -1].float()
        return (1 - self.share) * torch.log_softmax(scores.float(), -1) + self.share * torch.log_softmax(other, -1)


@torch.inference_mode()
def write(processor, items, model, heard, partner=None, partner_heard=None, share=0.5, beams=1, batch=8):
    """heard / partner_heard: functions from items to encoder output."""
    from transformers import LogitsProcessorList
    from transformers.modeling_outputs import BaseModelOutput

    out = []
    for k in range(0, len(items), batch):
        part = items[k:k + batch]
        with amp():
            h = heard(part)
            extra = {}
            if partner is not None:
                extra["logits_processor"] = LogitsProcessorList([Joint(partner, partner_heard(part), share)])
            ids = plain(model).generate(encoder_outputs=BaseModelOutput(last_hidden_state=h), language="ro", task="transcribe",
                                        num_beams=beams, do_sample=False, max_new_tokens=120, **extra)
        out += [t.strip() for t in processor.batch_decode(ids, skip_special_tokens=True)]
    return out


@torch.inference_mode()
def averaged(a, b, share=0.5):
    """One ordinary Whisper whose weights are the average of the two trained models."""
    mixed = load("whisper")
    target = dict(mixed.named_parameters())
    for model, part in ((a, 1 - share), (b, share)):
        model.merge_adapter()  # add the trained layers to the weights for a moment
        for name, value in plain(model).named_parameters():
            if "lora_" not in name:
                p = target[name.replace(".base_layer", "")]
                p.copy_(value * part if model is a else p + value * part)
        model.unmerge_adapter()
    return mixed


def variants(processor, items, a, b):
    """{name: transcripts} for every way of writing we compare. At most three models in memory."""
    from_a, from_b = (lambda x: upper_layers(a, "whisper", x)), (lambda x: upper_layers(b, "frapiz", x))
    out = {
        "A trained Whisper": write(processor, items, a, from_a),
        "A, 4 versions at once": write(processor, items, a, from_a, beams=4, batch=4),
        "B trained FraPiz": write(processor, items, b, from_b),
        "joint A+B": write(processor, items, a, from_a, b, from_b, 0.5),
    }
    set_strength(b, 0.0)  # B without its training is the original FraPiz
    out["original FraPiz"] = write(processor, items, b, from_b)
    out["joint A+original FraPiz 0.3"] = write(processor, items, a, from_a, b, from_b, 0.3)
    set_strength(b, 1.0)
    mixed = averaged(a, b)
    out["average of A and B"] = write(processor, items, mixed,
                                      lambda x: mixed.model.encoder(features(processor, x)).last_hidden_state)
    return out


def main():
    p = argparse.ArgumentParser()
    p.add_argument("mode", choices=["check", "final"])
    p.add_argument("--steps", type=int, default=600)
    p.add_argument("--tiny", action="store_true")
    a = p.parse_args()
    from transformers import WhisperProcessor

    processor = WhisperProcessor.from_pretrained(MODELS["whisper"])
    ours = recordings("train") + recordings("validation")
    extra = synthetic("synthetic/mixed") + synthetic("synthetic/russian")
    romanian, guard = parliament("romanian", 400), parliament("moldavian", 150)
    phrases = sorted({i["text"] for i in ours})
    random.Random(1).shuffle(phrases)
    if a.tiny:
        a.steps, phrases = 3, phrases[:12]
        ours = [i for i in ours if i["text"] in phrases]
        extra, romanian, guard = extra[:6], romanian[:6], guard[:4]
    faster = other_speeds(ours)
    print(f"{len(ours)} recordings, {len(faster)} at other speeds, {len(extra)} synthetic, {len(romanian)} plain Romanian", flush=True)
    models = {}
    for name, base in BASES.items():
        models[name] = load(base)
        lower_layers(base, models[name], processor, ours + faster + extra + romanian + guard)
    OUT.mkdir(parents=True, exist_ok=True)

    if a.mode == "final":
        for name, base in BASES.items():
            print(f"final model {name}", flush=True)
            tuned = add_lora(models[name])
            train(tuned, base, processor.tokenizer, ours + faster + extra + romanian, a.steps)
            tuned.save_pretrained(OUT / name)
            (OUT / name / "strength.txt").write_text("1.0")
        print("saved", OUT)
        return

    score, texts = {}, {}
    for fold, voice in enumerate(VOICES):
        hidden = set(phrases[fold::3])
        test = [i for i in ours if i["source"] == voice and i["text"] in hidden]
        learn = [i for i in ours + faster if i["source"] != voice and i["text"] not in hidden] + romanian
        learn += [i for i, near in zip(extra, near_copies(extra, hidden)) if not near]
        print(f"round {fold + 1}: {voice} unseen, learning from {len(learn)}, checking {len(test)}", flush=True)
        tuned = {}
        for name, base in BASES.items():
            print(f"  training {name}", flush=True)
            tuned[name] = add_lora(models[name])
            train(tuned[name], base, processor.tokenizer, learn, a.steps, seed=fold)
        for kind, items in [("mixed", test)] + ([("romanian", guard)] if fold == 0 else []):
            for variant, heard in variants(processor, items, tuned["A"], tuned["B"]).items():
                score.setdefault((kind, variant), []).append(measure(items, heard))
                texts.setdefault(kind, {}).setdefault(variant, {}).update({i["key"]: t for i, t in zip(items, heard)})
                show(f"  {kind}: {variant}", score[kind, variant][-1:])
        (OUT / "transcripts.json").write_text(json.dumps(texts, ensure_ascii=False), encoding="utf-8")
        models = {name: t.unload() for name, t in tuned.items()}  # back to the original models
        del tuned
        if DEVICE == "cuda":
            torch.cuda.empty_cache()
    for kind, title in (("mixed", "Unseen voice and unseen phrases, all three voices"), ("romanian", "Plain Moldovan Romanian")):
        print("\n" + title)
        for (k, variant), parts in score.items():
            if k == kind:
                show(variant, parts)


if __name__ == "__main__":
    main()
