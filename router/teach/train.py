"""Train our own decision model from the teacher's probabilities.

    .venv/bin/python -W ignore -m router.teach.train            about 4 minutes on an M1 Pro
    .venv/bin/python -W ignore -m router.teach.train --open-only   without any message written by Claude

Reads data/messages.jsonl (our situations) and data/teacher.jsonl (what Qwen thinks about every message). Rows marked
"used": false are too similar to a test message and are left out. Writes router/own/model.safetensors.
"""
import argparse
import csv
import json
import random
import re
import time

import numpy as np
import torch

from cleanup.normalize import normalize
from data.latin import to_latin
from router.common import DEPARTMENTS, ROOT, cleanup_version, load_recording_texts
from router.own import BASE, FILE, SHARPNESS
from router.route import FRAUD_LIMIT

LABELS = sorted(DEPARTMENTS)
TRAINED_FROM = 12  # layers 12 to 23 learn, layers 0 to 11 and the word table stay as they are
EPOCHS, BATCH = 4, 16
HABITS = [  # how people in Moldova write what they say, each used half of the time
    (r"\bpentru\b", "pintru"), (r"\bsunt\b", "is"), (r"\bacum\b", "amu"), (r"\bce\b", "ci"), (r"\bde\b", "di"),
    (r"\bpe\b", "pi"), (r"\beste\b", "ii"), (r"\bnu am\b", "nam"), (r"\bacesta\b", "ista"), (r"\bvreau\b", "vreu"),
    (r"\bnimic\b", "nica"), (r"ge\b", "je"), (r"ul\b", "u"), (r"\bputin\b", "oleaca")]


def messy(text, rng):
    """The same message typed quickly on a phone: Latin letters, glued words, missing letters."""
    text = to_latin(text, rng)
    text = re.sub(r"(\w)-(\w)", lambda m: m[1] + ("" if rng.random() < .7 else " ") + m[2], text)
    text = re.sub(r"[,.!?;:]", lambda m: m[0] if rng.random() < .25 else "", text)
    for pattern, spoken in HABITS:
        if rng.random() < .5:
            text = re.sub(pattern, spoken, text)
    words = text.split()
    for i, w in enumerate(words):
        if len(w) > 4 and rng.random() < .08:
            k = rng.randrange(1, len(w) - 1)
            words[i] = w[:k] + w[k + 1:]
    return " ".join(words)


def training_rows(open_only=False):
    """[{"key", "source", "text", "p"}]. All forms of one of our situations share its key and its judgement."""
    judged = [json.loads(x) for x in (ROOT / "data/teacher.jsonl").read_text(encoding="utf-8").splitlines()]
    groups = {r["group_id"]: r["p"] for r in judged if r["source"] == "ours" and r["used"]}
    if open_only:
        with open(ROOT / "data/sources.csv", encoding="utf-8") as f:
            groups = {r["group_id"]: groups[r["group_id"]] for r in csv.DictReader(f)
                      if r["group_id"] in groups and r["written_by"].startswith("qwen")}
    messages = [json.loads(x) for x in (ROOT / "data/messages.jsonl").read_text(encoding="utf-8").splitlines()]
    rows = [{"key": m["group_id"] + "ours", "source": "ours", "text": m["text"], "p": groups[m["group_id"]]}
            for m in messages if m["group_id"] in groups]
    return rows + [{"key": r["text"], "source": r["source"], "text": r["text"], "p": r["p"]}
                   for r in judged if r["source"] != "ours" and r["used"]]


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--open-only", action="store_true")
    p.add_argument("--seed", type=int, default=1)
    p.add_argument("--dry-run", action="store_true", help="train and test, but do not save")
    a = p.parse_args()
    from safetensors.torch import save_file
    from transformers import AutoModel, AutoTokenizer, logging

    logging.set_verbosity_error()
    device = "mps" if torch.backends.mps.is_available() else "cuda" if torch.cuda.is_available() else "cpu"
    torch.manual_seed(a.seed)
    rng, pick = random.Random(a.seed), np.random.default_rng(a.seed)
    rows = training_rows(a.open_only)
    keys = sorted({r["key"] for r in rows})
    rng.shuffle(keys)
    held = set(keys[:len(keys) // 10])  # for the confidence correction and the limit, never trained on
    train, check = [r for r in rows if r["key"] not in held], [r for r in rows if r["key"] in held]
    target, check_target = [np.array([[r["p"][d] for d in LABELS] for r in part], np.float32) for part in (train, check)]

    tokenizer = AutoTokenizer.from_pretrained(BASE, local_files_only=True)
    model = AutoModel.from_pretrained(BASE, local_files_only=True, dtype=torch.float32, add_pooling_layer=False).to(device)
    head = torch.nn.Linear(model.config.hidden_size, len(LABELS)).to(device)
    for name, q in model.named_parameters():
        layer = re.search(r"encoder\.layer\.(\d+)\.", name)
        q.requires_grad = bool(layer) and int(layer[1]) >= TRAINED_FROM
    body = [q for q in model.parameters() if q.requires_grad]

    def scores(texts):
        batch = tokenizer(texts, padding=True, truncation=True, max_length=128, return_tensors="pt").to(device)
        return head(torch.nn.functional.normalize(model(**batch).last_hidden_state[:, 0], dim=-1) * SHARPNESS)

    steps = EPOCHS * (len(train) // BATCH)
    optimizer = torch.optim.AdamW([{"params": body, "lr": 2e-5}, {"params": head.parameters(), "lr": 2e-3}], weight_decay=.01)
    schedule = torch.optim.lr_scheduler.LambdaLR(
        optimizer, lambda s: min((s + 1) / (steps * .1), max(.02, (steps - s) / (steps * .9))))
    rare = target.sum(0)
    chance = (target * np.clip(rare.mean() / rare, .3, 3)).sum(1)  # show all departments about equally often
    print(f"{len(train)} messages, {steps} steps, {sum(q.numel() for q in body) / 1e6:.0f} million numbers learn", flush=True)
    model.train()
    start = time.time()
    for _ in range(steps):
        chosen = pick.choice(len(train), BATCH, p=chance / chance.sum())
        texts = [normalize(messy(r["text"], rng) if rng.random() < .5 and r["source"] != "banking77" else r["text"])
                 for r in (train[i] for i in chosen)]
        wanted = torch.tensor(target[chosen], device=device)  # the teacher's full opinion, not only its answer
        loss = -(wanted * torch.log_softmax(scores(texts), -1)).sum(-1).mean()
        loss.backward()
        torch.nn.utils.clip_grad_norm_(body, 1.0)
        optimizer.step()
        schedule.step()
        optimizer.zero_grad()
    model.eval()

    @torch.no_grad()
    def all_scores(texts):
        return torch.cat([scores([normalize(t) for t in texts[i:i + 32]]) for i in range(0, len(texts), 32)]).float().cpu().double()

    raw, wanted = all_scores([r["text"] for r in check]), torch.tensor(check_target).double()
    options = np.linspace(.5, 4, 71)
    temperature = float(options[np.argmin([-(wanted * torch.log_softmax(raw / t, -1)).sum(-1).mean() for t in options])])
    sure, best = torch.softmax(raw / temperature, -1).max(1)
    same, sure = best.numpy() == check_target.argmax(1), sure.numpy()
    limit = next((float(t) for t in np.unique(sure) if (~same[sure >= t]).mean() <= .02), 1.01)
    print(f"{time.time() - start:.0f} s. On held-out messages it agrees with the teacher on {same.mean():.1%}. "
          f"Temperature {temperature:.2f}, sure from {limit:.2f}")

    _, truth, texts = zip(*load_recording_texts())
    probs = torch.softmax(all_scores(texts) / temperature, -1).numpy()
    answer = [("FRAUD" if q[LABELS.index("FRAUD")] >= FRAUD_LIMIT else LABELS[q.argmax()]) for q in probs]
    right, alone = np.array([x == y for x, y in zip(answer, truth)]), probs.max(1) >= limit
    print(f"115 bank phrases, never trained on: {right.sum()} right, sure about {alone.sum()}, of those {(~right[alone]).sum()} wrong")
    if not a.dry_run:
        ours = {n: q.detach().half().cpu().contiguous() for n, q in model.named_parameters() if q.requires_grad}
        ours |= {f"decision.{n}": q.detach().float().cpu().contiguous() for n, q in head.named_parameters()}
        about = {"labels": LABELS, "limit": limit, "temperature": temperature, "cleanup": cleanup_version(),
                 "trained": time.strftime("%Y-%m-%d"), "teacher": "Qwen3.6-27B (Apache-2.0)", "base": f"{BASE} (MIT)"}
        FILE.parent.mkdir(exist_ok=True)
        save_file(ours, FILE, {k: json.dumps(v) for k, v in about.items()})
        print("saved", FILE)


if __name__ == "__main__":
    main()
