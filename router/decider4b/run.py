"""Teach an open 4B Jev-style model (Mapika/decider-4b, Apache 2.0) Moldovan and bank topics, with LoRA on a free Colab T4.

    python run.py --minutes 50 [--probe] [--model Mapika/decider-4b] [--lr 1e-4] [--rank 32] [--tokens 3000]

Needs train.jsonl.gz, held.jsonl.gz and test.jsonl.gz in the current folder. Writes adapter/, before.jsonl and after.jsonl.
First measures the model as it is, then trains, keeps the best version on held-out questions, and measures once more.
"""
import argparse, collections, gzip, json, math, random, string, time
import numpy as np, torch, torch.nn.functional as F
from transformers import AutoModelForCausalLM, AutoTokenizer
from peft import LoraConfig, get_peft_model
A = argparse.ArgumentParser(); A.add_argument("--model", default="Mapika/decider-4b"); A.add_argument("--minutes", type=float, default=50)
A.add_argument("--lr", type=float, default=1e-4); A.add_argument("--rank", type=int, default=32); A.add_argument("--tokens", type=int, default=3000); A.add_argument("--probe", action="store_true")
a = A.parse_args(); DEV = 'cuda' if torch.cuda.is_available() else 'cpu'
DTYPE = torch.float32 if DEV == 'cpu' else torch.bfloat16 if torch.cuda.get_device_capability()[0] >= 8 else torch.float16
torch.manual_seed(1); rng = random.Random(1)
load = lambda n: [json.loads(l) for l in gzip.open(f"{n}.jsonl.gz", "rt", encoding="utf-8")]
train, held, test = load("train"), load("held"), load("test")
tok = AutoTokenizer.from_pretrained(a.model); enc = lambda s: tok.encode(s, add_special_tokens=False)
U = string.ascii_uppercase; LAB = [(n, i[0]) for n in list(U) + [x + y for x in U for y in U] if len(i := enc(n)) == 1][:255]
OPEN = enc("\n("); LET = torch.tensor([i for _, i in LAB], device=DEV)
def build(r, shuffle=False):
    """Exactly the prompt decider-4b was trained with. Options are shuffled in training, except the levels of a scale."""
    o, p = r["o"], r["p"]
    if shuffle and r["k"] != "score":
        ix = list(range(len(o))); rng.shuffle(ix); o, p = [o[i] for i in ix], [p[i] for i in ix]
    ids = enc("Context:\n" + r["t"])[:1024]; head = f"\n\nQuestion: {r['q']}\nOptions:"
    if len(o) <= 10: ids = ids + enc(head + "".join(f"\n({U[j]}) {x}" for j, x in enumerate(o)) + "\nAnswer: (")
    else:
        ids = ids + enc(head)
        for j, x in enumerate(o): ids += OPEN + [LAB[j][1]] + enc(f") {x}")
        ids += enc("\nAnswer: (")
    return ids, p, r["k"]
model = AutoModelForCausalLM.from_pretrained(a.model, dtype=DTYPE).to(DEV); model.config.use_cache = False
gb = lambda f: round(f() / 1e9, 1) if DEV == "cuda" else 0
print(torch.cuda.get_device_name(0) if DEV == "cuda" else "CPU", DTYPE, "| model uses", gb(torch.cuda.memory_allocated), "GB", flush=True)
def logits(batch):
    n = max(len(x[0]) for x in batch); n = (n + 31) // 32 * 32
    ids = torch.full((len(batch), n), tok.pad_token_id or 0); mask = torch.zeros_like(ids)
    for i, (x, *_ ) in enumerate(batch): ids[i, :len(x)] = torch.tensor(x); mask[i, :len(x)] = 1
    with torch.autocast(DEV, dtype=DTYPE, enabled=DEV == "cuda"):
        base = model.get_base_model() if hasattr(model, "get_base_model") else model
        h = base.model(input_ids=ids.to(DEV), attention_mask=mask.to(DEV), use_cache=False).last_hidden_state
    h = h[torch.arange(len(batch)), torch.tensor([len(x[0]) - 1 for x in batch])].float()
    out = h @ base.lm_head.weight[LET].float().T
    return [out[i, :len(x[1])] for i, x in enumerate(batch)]
@torch.no_grad()
def predict(rows, size=16):
    model.eval(); items = [build(r) for r in rows]; order = sorted(range(len(rows)), key=lambda i: len(items[i][0])); res = [None] * len(rows)
    for s in range(0, len(order), size):
        part = order[s:s + size]
        for i, l in zip(part, logits([items[i] for i in part])): res[i] = l.cpu()
    model.train(); return res
def check(rows, raw):
    g = collections.defaultdict(list)
    for r, l in zip(rows, raw):
        w = torch.tensor(r["p"]); g[r["g"]].append((int(l.argmax()) == int(w.argmax()), float(-(w * torch.log_softmax(l, -1)).sum() + (w * w.clamp_min(1e-9).log()).sum())))
    return ", ".join(f"{k} {np.mean([x for x, _ in v]):.0%} of {len(v)}" for k, v in sorted(g.items())), float(np.mean([np.mean([x for _, x in v]) for v in g.values()]))
def save_test(name):
    t = time.time(); raw = predict(test)
    with open(f"{name}.jsonl", "w") as f:
        for r, l in zip(test, raw): f.write(json.dumps({"task": r["g"], "id": r["id"], "p": dict(zip(r["names"], [round(float(x), 5) for x in torch.softmax(l, -1)])), "s": 0}) + "\n")
    print(f"wrote {name}.jsonl, {(time.time() - t) / len(test) * 1000:.0f} ms per question", flush=True)
t = time.time(); few = held[::4]; raw = predict(few); print(f"as it is: {check(few, raw)} | {(time.time() - t) / len(few) * 1000:.0f} ms each", "| NaN" if any(torch.isnan(x).any() for x in raw) else "", flush=True)
save_test("before")
names = sorted({n.split(".")[-1] for n, m in model.named_modules() if isinstance(m, torch.nn.Linear)} - {"lm_head"}); print("LoRA on", names, flush=True)
model.gradient_checkpointing_enable(gradient_checkpointing_kwargs={"use_reentrant": False}); model.enable_input_require_grads()
model = get_peft_model(model, LoraConfig(r=a.rank, lora_alpha=2 * a.rank, lora_dropout=.05, target_modules=names))
learn = [p for p in model.parameters() if p.requires_grad]
for p in learn: p.data = p.data.float()
print(round(sum(p.numel() for p in learn) / 1e6), "million numbers learn", flush=True)
opt = torch.optim.AdamW(learn, lr=a.lr, weight_decay=.01); scaler = torch.amp.GradScaler("cuda", init_scale=1024, enabled=DTYPE == torch.float16)
def batches():
    while True:
        pool = sorted((build(r, True) for r in rng.sample(train, 600)), key=lambda x: len(x[0])); made, now = [], []
        for x in pool:
            if len(x[0]) > 900: continue
            if now and (len(now) + 1) * len(x[0]) > a.tokens: made.append(now); now = []
            now.append(x)
        rng.shuffle(made); yield from made
start, step, shown, seen, last, best = time.time(), 0, 0, [], 0, 9e9
def keep():
    global best
    text, d = check(few, predict(few))
    if d < best: best = d; model.save_pretrained("adapter")
    print(f"{(time.time() - start) / 60:4.0f} min, {step} steps, {shown} examples, loss {np.mean(seen[-40:]):.3f} | {text} | distance {d:.4f}{' *best' if d == best else ''}", flush=True)
for b in batches():
    done = (time.time() - start) / 60 / a.minutes
    if done >= 1 or (a.probe and step >= 12): break
    for g in opt.param_groups: g["lr"] = a.lr * min(1, (step + 1) / 30, max(.03, (1 - done) / .85))
    loss = 0
    for l, (_, p, k) in zip(logits(b), b):
        w = torch.tensor(p, device=l.device, dtype=torch.float32); lp = torch.log_softmax(l, -1); e = lp.exp() - w
        loss = loss - (w * lp).sum() + .5 * (e ** 2).sum() + (.5 * (e.cumsum(0)[:-1] ** 2).mean() if k == "score" else 0)
    loss = loss / len(b); scaler.scale(loss).backward(); scaler.unscale_(opt); torch.nn.utils.clip_grad_norm_(learn, 1.0); scaler.step(opt); scaler.update(); opt.zero_grad()
    step += 1; shown += len(b); seen.append(loss.item())
    if step in (5, 12, 50): print(f"step {step}: {(time.time() - start) / step:.2f} s per step, {shown} examples, loss {np.mean(seen):.3f}, memory {gb(torch.cuda.max_memory_allocated)} GB", flush=True)
    if int(done * 7) > last: last = int(done * 7); keep()
if a.probe: raise SystemExit
keep()
from peft import set_peft_model_state_dict
from safetensors.torch import load_file
set_peft_model_state_dict(model, load_file("adapter/adapter_model.safetensors")); raw = predict(held); text, d = check(held, raw); T = {}
for k in ("choice", "noul", "score"):
    mine = [(l, torch.tensor(r["p"])) for r, l in zip(held, raw) if r["k"] == k]
    T[k] = min(np.linspace(.5, 4, 71), key=lambda t: np.mean([float(-(w * torch.log_softmax(l / t, -1)).sum()) for l, w in mine]))
print(f"BEST: {text} | distance {d:.4f} | temperature { {k: round(float(v), 2) for k, v in T.items()} }", flush=True); json.dump({k: float(v) for k, v in T.items()}, open("adapter/temperature.json", "w"))
save_test("after"); print("ALL DONE", flush=True)
