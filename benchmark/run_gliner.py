"""Fastino GLiNER2.5-multi-Decide, a small multilingual "System One" model, on this computer. Nothing is sent online.

It needs its own environment, because it wants other library versions than ours:

    uv venv --python 3.12 out/system_one/venv
    uv pip install --python out/system_one/venv/bin/python "gliner2[local]==2.2.0"
    hf download fastino/GLiNER2.5-multi-Decide --local-dir out/system_one/gliner-multi     # 1.15 GB, Apache 2.0
    out/system_one/venv/bin/python -m benchmark.run_gliner

Two ways of asking: with the same instructions and rules as every other model, and with the category descriptions only,
as its own documentation shows.
"""
import json
import time

import torch
from gliner2.classification import ClassificationSchema, Classifier

from benchmark.run_system_one import B, DL, Q, question

model = Classifier.from_pretrained(str(B.parent / "out/system_one/gliner-multi"))
device = "mps" if torch.backends.mps.is_available() else "cpu"
if hasattr(model, "to"):
    model.to(device)
for name, rules in (("gliner-multi", True), ("gliner-multi, descriptions only", False)):
    with open(DL / "system_one" / (name + ".jsonl"), "w", encoding="utf-8") as f:
        for task in Q:
            q = question(task)
            labels = q["criteria"] if any(q["criteria"].values()) else list(q["criteria"])
            extra = {"instruction": q["instructions"]} if rules else {}
            schema = ClassificationSchema().single("department" if len(labels) == 8 else "category", labels, **extra)
            for i, text in Q[task]["items"]:
                start = time.time()
                p = dict(next(iter(model.classify(text, schema).tasks.values())).probabilities)
                f.write(json.dumps({"task": task, "id": i, "p": {k: round(v, 5) for k, v in p.items()}, "s": round(time.time() - start, 4)}) + "\n")
            print(name, task, flush=True)
