"""Qwen3.6-27B read as a Jev-style model: any question and options in, one probability per option out, nothing written.

The best teacher we have: level with Perplexity's 27B model on our tests, offline on a Mac with 32 GB. 3 to 4.5 s per question.

    llama-server -m Qwen3.6-27B-Q4_K_M.gguf -c 4096 --parallel 1 -ngl 99 --port 8093      # unsloth/Qwen3.6-27B-GGUF, 16.8 GB
    PYTHONPATH=. .venv/bin/python router/decider4b/teacher.py                             # our benchmark
"""
import json, math, string, sys, time, urllib.request
from pathlib import Path
sys.path.insert(0, "."); from benchmark.run_system_one import Q, DL, question
U = "http://127.0.0.1:8093"; L = list(string.ascii_uppercase) + [a + b for a in string.ascii_uppercase for b in string.ascii_uppercase]
post = lambda p, b: json.load(urllib.request.urlopen(urllib.request.Request(U + p, json.dumps(b).encode(), {"Content-Type": "application/json"}), timeout=300))
LAB = []
for n in L:
    t = post("/tokenize", {"content": n})["tokens"]
    if len(t) == 1: LAB.append((n, t[0]))
    if len(LAB) == 100: break
def decide(q, options, text):
    lines = "\n".join(f"{LAB[j][0]}) {n}: {d}" if d else f"{LAB[j][0]}) {n.replace('_', ' ')}" for j, (n, d) in enumerate(options))
    prompt = f"<|im_start|>user\n{q}\n\nOptions:\n{lines}\n\nMessage:\n{text}\n\nAnswer with the letter of the best option only.<|im_end|>\n<|im_start|>assistant\n<think>\n\n</think>\n\n"
    r = post("/completion", {"prompt": prompt, "n_predict": 1, "temperature": 0, "n_probs": 400, "cache_prompt": True, "post_sampling_probs": False})
    got = {x["id"]: x["logprob"] for x in r["completion_probabilities"][0]["top_logprobs"]}
    p = [math.exp(got.get(LAB[j][1], -25)) for j in range(len(options))]; s = sum(p) or 1
    return [x / s for x in p], s
if __name__ == "__main__":
    out = DL / "system_one/qwen-27b-one-step.jsonl"; done = {(x["task"], x["id"]) for x in map(json.loads, open(out))} if out.exists() else set(); low = 0
    for k in ("bank_mixed", "bank_real", "town", "banking77_en", "massive_ro", "bank_ro", "bank_ru"):
        s = question(k); o = list(s["criteria"].items()); t0 = time.time(); n = 0
        for i, t in Q[k]["items"]:
            if (k, i) in done: continue
            t1 = time.time(); p, mass = decide(s["instructions"], o, t); low += mass < .9; n += 1
            open(out, "a").write(json.dumps({"task": k, "id": i, "p": dict(zip(s["criteria"], [round(x, 5) for x in p])), "s": round(time.time() - t1, 3)}) + "\n")
        print(k, n, f"{(time.time() - t0) / max(n, 1):.2f} s each, low mass {low}", flush=True)
