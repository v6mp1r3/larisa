"""Train the Jev-style model (router/system_one.py) on this computer.

    .venv/bin/python -W ignore -m router.teach.system_one_train --minutes 45

What we took from published work on this type of model:
- learn the teacher's full probabilities, not only its answer (Autotrust JEV; Perplexity's small decider)
- loss = cross-entropy + Brier, plus the ranked probability score for scales (Valen-Decision-1.5, arXiv 2612.19976)
- train the new scoring layer first, then everything together (Valen)
- options that do not see each other and share a start position, so their order cannot matter; lists without the right option;
  confusable wrong options (ZeroPoint, arXiv 2611.12992)
- many names for the same option (Ru-Jev, arXiv 2611.08439)
- one shared scoring layer for any number of options; correct the confidence on messages that were never trained on (S. Raschka,
  "Language Models for Text Classification: From Bag-of-Words to Jev")
- keep the version that is best on held-out messages, because these models overtrain quickly (Ru-Jev)

It never sees the 115 phrases, the town-hall requests or the real messages. Whole places (for example a gym) are kept out of
training to check that it can answer questions with options it has never seen.
"""
import argparse
import json
import random
import re
import time

import numpy as np
import torch

from cleanup.normalize import normalize
from router.common import DEPARTMENTS, cleanup_version
from router.system_one import FILE, build, encode, scores
from router.teach.system_one_data import BANK, Examples
from router.teach.train import messy

BASES = {"reranker": "BAAI/bge-reranker-v2-m3", "m3": "BAAI/bge-m3"}
BRIER, RANKED = .5, .5


def check_set(examples):
    """[(group, type, question, options, message, probabilities)] that were never trained on."""
    rng, out = random.Random(0), []
    for r in examples.bank["check"]:
        out.append(("bank", "choice", BANK, list(DEPARTMENTS.items()), r["text"], [r["p"][d] for d in DEPARTMENTS]))
    for r in examples.asked["check"]:
        for k, q in enumerate(r["questions"]):
            out.append((("bank " if r["place"] == "bank" else "new place ") + q["type"], q["type"], *examples.asked_one(r, rng, k, plain=True)))
    return sorted(out, key=lambda x: len(x[4]))


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--base", choices=BASES, default="reranker")
    p.add_argument("--from-layer", type=int, default=12)
    p.add_argument("--minutes", type=float, default=45)
    p.add_argument("--tokens", type=int, default=3000, help="tokens per step")
    p.add_argument("--lr", type=float, default=3e-5)
    p.add_argument("--checks", type=int, default=8)
    p.add_argument("--seed", type=int, default=1)
    p.add_argument("--dry-run", action="store_true")
    p.add_argument("--resume", action="store_true", help="continue from the saved model; it is replaced only by a better one")
    a = p.parse_args()
    from safetensors import safe_open
    from safetensors.torch import save_file
    from transformers import AutoTokenizer

    device = "mps" if torch.backends.mps.is_available() else "cuda" if torch.cuda.is_available() else "cpu"
    torch.manual_seed(a.seed)
    rng, examples = random.Random(a.seed), Examples()
    tokenizer = AutoTokenizer.from_pretrained(BASES[a.base], local_files_only=True)
    body, head = build(BASES[a.base])
    body, head = body.to(device), head.to(device)
    for name, q in body.named_parameters():
        layer = re.search(r"encoder\.layer\.(\d+)\.", name)
        q.requires_grad = bool(layer) and int(layer[1]) >= a.from_layer
    learn = {n: q for n, q in body.named_parameters() if q.requires_grad} | {f"head.{n}": q for n, q in head.named_parameters()}
    if a.resume:
        with safe_open(FILE, "pt") as f, torch.no_grad():
            for n, q in learn.items():
                q.copy_(f.get_tensor(n).float().to(device))
    in_body = [q for n, q in learn.items() if not n.startswith("head.")]
    optimizer = torch.optim.AdamW([{"params": in_body, "lr": a.lr}, {"params": head.parameters(), "lr": a.lr * 20}], weight_decay=.01)
    rates = [g["lr"] for g in optimizer.param_groups]

    def batches():
        """Examples of similar length together, so that little is wasted on filling up."""
        while True:
            pool = []
            for _ in range(400):
                question, options, text, target, ours, scale = examples.draw(rng)
                text = normalize(messy(text, rng) if ours and rng.random() < .5 else text)
                pool.append((encode(tokenizer, question, options, text), target, scale))
            pool = sorted((x for x in pool if len(x[0][0]) <= 700), key=lambda x: len(x[0][0]))
            made, now = [], []
            for x in pool:
                if now and (len(now) + 1) * len(x[0][0]) > a.tokens:
                    made.append(now)
                    now = []
                now.append(x)
            rng.shuffle(made)
            yield from made

    asked = check_set(examples)
    ready = [encode(tokenizer, q, o, normalize(t)) for *_, q, o, t, _ in asked]
    wanted = [torch.tensor(x[5]).double() for x in asked]

    def measure(every=1):
        body.eval()
        part = ready[::every]
        with torch.no_grad():
            raw = [s.cpu().double() for i in range(0, len(part), 24) for s in scores(body, head, part[i:i + 24], device)]
        body.train()
        groups = {}
        for r, w, x in zip(raw, wanted[::every], asked[::every]):
            groups.setdefault(x[0], []).append((-(w * torch.log_softmax(r, -1)).sum().item() + (w * w.clamp_min(1e-9).log()).sum().item(), int(r.argmax()) == int(w.argmax())))
        text = ", ".join(f"{g} {np.mean([s for _, s in v]):.0%} of {len(v)}" for g, v in sorted(groups.items()))
        return text, float(np.mean([np.mean([x for x, _ in v]) for v in groups.values()])), raw  # every group counts the same

    def loss_of(batch):
        total = 0
        for s, (_, target, scale) in zip(scores(body, head, [x for x, *_ in batch], device), batch):
            t, logp = torch.tensor(target, dtype=torch.float32, device=device), torch.log_softmax(s, -1)
            wrong = logp.exp() - t
            total = total - (t * logp).sum() + BRIER * (wrong ** 2).sum()
            if scale:
                total = total + RANKED * (wrong.cumsum(0)[:-1] ** 2).mean()
        return total / len(batch)

    print(f"{a.base}, layers from {a.from_layer}: {sum(q.numel() for q in learn.values()) / 1e6:.0f} million numbers learn, {len(asked)} questions held out, "
          f"new places: {examples.held_places}", flush=True)
    body.train()
    start, step, shown, seen, last, best = time.time(), 0, 0, [], 0, (9e9, None, 0)

    def keep():
        nonlocal best
        text, held, _ = measure(3)  # every third question, to save time
        if held < best[0]:
            best = (held, {n: q.detach().to("cpu", copy=True) for n, q in learn.items()}, step)
        print(f"{(time.time() - start) / 60:4.0f} min, {step} steps, {shown} examples, loss {np.mean(seen[-20:]):.3f} | never trained on: {text} | distance {held:.4f}", flush=True)

    if a.resume:
        seen.append(float("nan"))
        keep()
    for batch in batches():
        done = (time.time() - start) / 60 / a.minutes
        if done >= 1:
            break
        optimizer.param_groups[0]["lr"] = rates[0] * min(max(0, (done - .04) / .06), 1, max(.02, (1 - done) / .85))  # the scoring layer learns alone at first
        optimizer.param_groups[1]["lr"] = rates[1] * min(1, (step + 1) / 30, max(.02, (1 - done) / .85))
        loss = loss_of(batch)
        loss.backward()
        torch.nn.utils.clip_grad_norm_(list(learn.values()), 1.0)
        optimizer.step()
        optimizer.zero_grad()
        step, shown = step + 1, shown + len(batch)
        if step % 10 == 0:
            seen.append(loss.item())
        if int(done * a.checks) > last:
            last = int(done * a.checks)
            keep()
    keep()
    with torch.no_grad():
        for n, q in learn.items():
            q.copy_(best[1][n].to(device))
    text, held, raw = measure()
    options, temperature = np.linspace(.5, 3, 51), {}
    for kind in ("choice", "noul", "score"):
        mine = [(r, w) for r, w, x in zip(raw, wanted, asked) if x[1] == kind]
        temperature[kind] = float(options[np.argmin([np.mean([-(w * torch.log_softmax(r / t, -1)).sum().item() for r, w in mine]) for t in options])])
    bank = [(torch.softmax(r / temperature["choice"], -1), w) for r, w, x in zip(raw, wanted, asked) if x[0] == "bank"]
    sure, same = np.array([float(r.max()) for r, _ in bank]), np.array([int(r.argmax()) == int(w.argmax()) for r, w in bank])
    limit = next((float(t) for t in np.unique(sure) if (~same[sure >= t]).mean() <= .02), 1.01)
    print(f"best after {best[2]} of {step} steps, {(time.time() - start) / 60:.0f} min | {text} | distance {held:.4f}, temperature {temperature}, bank sure from {limit:.2f}", flush=True)
    if a.resume and best[2] == 0:
        print("no improvement: the saved model stays")
    elif not a.dry_run:
        ours = {n: (q.half() if not n.startswith("head.") else q).contiguous() for n, q in best[1].items()}
        about = {"base": BASES[a.base], "temperature": temperature, "bank_limit": limit, "cleanup": cleanup_version(), "trained": time.strftime("%Y-%m-%d"),
                 "examples": shown, "held_places": examples.held_places, "teachers": "Qwen3.6-27B (bank departments), Claude Haiku 5.5 (other questions)"}
        FILE.parent.mkdir(exist_ok=True)
        save_file(ours, FILE, {k: json.dumps(v) for k, v in about.items()})
        print("saved", FILE, f"{FILE.stat().st_size / 1e6:.0f} MB", flush=True)


if __name__ == "__main__":
    main()
