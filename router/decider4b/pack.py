"""Training files for the stronger Jev-style model on Colab. Not needed to train: the files are in data/. Only invented and public messages: never the 40 real ones.

    Needs the public downloads of benchmark/build.py in out/bench/.
    PYTHONPATH=. .venv/bin/python -W ignore router/decider4b/pack.py
"""
import gzip, json, random
from cleanup.normalize import normalize
from router.teach.system_one_data import Examples
from router.teach.system_one_train import check_set
from router.teach.train import messy
from benchmark.run_system_one import Q, question

OUT = "router/decider4b/data/"
def row(q, options, text, p, kind, **more):
    """The way decider-4b was trained to read questions: yes/no as no, yes; scale levels with their number."""
    pairs = list(zip([tuple(o) for o in options], p))
    if kind == "noul": pairs = sorted(pairs, key=lambda x: str(x[0][0]).lower() not in ("no", "nu", "нет"))
    names = [str(n) if not d else f"{n}: {d}" for (n, d), _ in pairs]
    if kind == "score": names = [f"{i}: {n}" for i, n in enumerate(names)]
    return {"q": q, "o": names, "t": normalize(text), "p": [round(float(x), 4) for _, x in pairs], "k": kind, **more}
e, rng = Examples(), random.Random(7)
train = []
while len(train) < 16000:
    q, o, t, p, ours, scale = e.draw(rng)
    kind = "score" if scale else "noul" if len(o) == 2 and {str(x[0]).lower() for x in o} == {"yes", "no"} else "choice"
    train.append(row(q, o, messy(t, rng) if ours and rng.random() < .4 else t, p, kind))
held = [row(q, o, t, p, k, g=g) for g, k, q, o, t, p in check_set(e)]
test = []
for task in Q:
    if task == "bank_real": continue  # private
    spec = question(task)
    for i, t in Q[task]["items"]:
        test.append(row(spec["instructions"], list(spec["criteria"].items()), t, [0] * len(spec["criteria"]), "choice", g=task, id=i, names=list(spec["criteria"])))
private = [normalize(t) for _, t in Q.get("bank_real", {"items": []})["items"]]
seen = {r["t"] for r in test}
train = [r for r in train if r["t"] not in seen]
texts = {r["t"] for r in train + held + test}
assert not texts & set(private) and not any(t in json.dumps(r, ensure_ascii=False) for t in private for r in test), "private message in the files"
for name, rows in (("train", train), ("held", held), ("test", test)):
    with gzip.open(f"{OUT}{name}.jsonl.gz", "wt", encoding="utf-8") as f: f.writelines(json.dumps(r, ensure_ascii=False) + "\n" for r in rows)
tests = {r["t"] for r in test}
print(len(train), len(held), len(test), "test messages inside training:", sum(r["t"] in tests for r in train), "| private checked:", len(private))
