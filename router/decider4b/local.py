"""Try the trained model on a Mac and write answers that benchmark/score_system_one.py can read.

    uv pip install --python .venv/bin/python peft
    PYTHONPATH=. .venv/bin/python -W ignore router/decider4b/local.py --adapter out/decider4b/adapter             # one example
    PYTHONPATH=. .venv/bin/python -W ignore router/decider4b/local.py --adapter out/decider4b/adapter --benchmark  # every test, also the private one

Downloads Mapika/decider-4b once (8.4 GB). The private test only runs where records/real_messages.csv was used to build out/bench/.
"""
import argparse, json, string, time
from pathlib import Path
import torch
from peft import PeftModel
from transformers import AutoModelForCausalLM, AutoTokenizer
from cleanup.normalize import normalize
from benchmark.run_system_one import DL, Q, question
A = argparse.ArgumentParser(); A.add_argument("--model", default="Mapika/decider-4b"); A.add_argument("--adapter"); A.add_argument("--benchmark", action="store_true"); A.add_argument("--name", default="decider-4b-moldovan")
a = A.parse_args(); DEV = "mps" if torch.backends.mps.is_available() else "cpu"
tok = AutoTokenizer.from_pretrained(a.model); enc = lambda s: tok.encode(s, add_special_tokens=False)
model = AutoModelForCausalLM.from_pretrained(a.model, dtype=torch.float16 if DEV == "mps" else torch.float32)
if a.adapter: model = PeftModel.from_pretrained(model, a.adapter).merge_and_unload()
model = model.to(DEV).eval()
T = json.load(open(Path(a.adapter) / "temperature.json")) if a.adapter else {"choice": 1.0, "noul": 1.0, "score": 1.0}
U = string.ascii_uppercase; LAB = [i[0] for n in list(U) + [x + y for x in U for y in U] if len(i := enc(n)) == 1][:255]

@torch.no_grad()
def decide(q, options, text, kind="choice"):
    """Probabilities in the order of options, [(name, description or None)]. Same prompt as run.py."""
    o = [f"{n}: {d}" if d else str(n) for n, d in options]
    ids = enc("Context:\n" + normalize(text))[:1024]; head = f"\n\nQuestion: {q}\nOptions:"
    if len(o) <= 10: ids += enc(head + "".join(f"\n({U[j]}) {x}" for j, x in enumerate(o)) + "\nAnswer: (")
    else:
        ids += enc(head)
        for j, x in enumerate(o): ids += enc("\n(") + [LAB[j]] + enc(f") {x}")
        ids += enc("\nAnswer: (")
    h = model.model(input_ids=torch.tensor([ids], device=DEV), use_cache=False).last_hidden_state[0, -1].float()
    return torch.softmax((model.lm_head.weight[torch.tensor(LAB[:len(o)], device=DEV)].float() @ h).cpu().double() / T[kind], -1).tolist()

if a.benchmark:
    out = DL / "system_one" / f"{a.name}.jsonl"; out.parent.mkdir(parents=True, exist_ok=True)
    with open(out, "w") as f:
        for k in Q:
            s = question(k); o = list(s["criteria"].items())
            for i, t in Q[k]["items"]:
                t0 = time.time(); p = decide(s["instructions"], o, t)
                f.write(json.dumps({"task": k, "id": i, "p": dict(zip(s["criteria"], [round(x, 5) for x in p])), "s": round(time.time() - t0, 3)}) + "\n")
            print(k, len(Q[k]["items"]), flush=True)
    print("now run: .venv/bin/python -W ignore -m benchmark.score_system_one")
else:
    print(decide("Which department should get this message?", [("CARD", "Cards and cash machines"), ("CREDIT", "Loans")], "Alo, банкомат mi-a înghițit cardul, что делать?"))
