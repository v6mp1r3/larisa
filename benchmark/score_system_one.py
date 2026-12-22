"""Compare "System One" decision models with ours: right answers, quality of the probabilities, fraud, speed.

    .venv/bin/python -W ignore -m benchmark.score_system_one --ours   # first run ours, one message at a time
    .venv/bin/python -W ignore -m benchmark.score_system_one          # print the tables

Every file in out/bench/system_one/ has one line per message: the probability of every option, and the seconds it took.
"""
import json
import sys
import time
from math import comb

import numpy as np

from benchmark.score import A, B, DL, Q, TASKS, automatic, wilson

BANK = [k for k in ("bank_mixed", "bank_ro", "bank_ru", "bank_real") if k in Q]
FRAUD_LIMIT = 0.20  # the rule of our router: 20% is enough to call it fraud


def run_ours():
    from cleanup.normalize import normalize
    from router import own
    own.probabilities(["salut"])  # load first, so that loading is not counted
    with open(DL / "system_one/ours.jsonl", "w", encoding="utf-8") as f:
        for task in BANK:
            for i, text in Q[task]["items"]:
                start = time.time()
                p = own.probabilities([normalize(text)])[0]
                f.write(json.dumps({"task": task, "id": i, "p": {k: round(float(v), 5) for k, v in p.items()}, "s": round(time.time() - start, 4)}) + "\n")


def auroc(score, positive):
    """Chance that a random scam gets a higher fraud probability than a random other message."""
    a, b = score[positive], score[~positive]
    return float(((a[:, None] > b[None]).sum() + .5 * (a[:, None] == b[None]).sum()) / len(a) / len(b))


def same(a, b):
    """Exact McNemar test: the chance of a difference this large if both models were equally good."""
    x, y = int((a & ~b).sum()), int((~a & b).sum())
    return min(1.0, 2 * sum(comb(x + y, k) for k in range(min(x, y) + 1)) / 2 ** (x + y)) if x + y else 1.0


def main():
    models = {f.stem: {(x["task"], x["id"]): x for x in map(json.loads, open(f, encoding="utf-8"))} for f in sorted((DL / "system_one").glob("*.jsonl"))}
    scores, right = {}, {}
    for task in TASKS:
        if task not in Q:
            continue
        labels, ids = Q[task]["labels"], list(A[task])
        truth = np.array([labels.index(A[task][i][1]) for i in ids])
        for m, rows in models.items():
            if not all((task, i) in rows for i in ids):
                print("incomplete:", m, task, sum((task, i) in rows for i in ids), "of", len(ids))
                continue
            P = np.array([[rows[task, i]["p"].get(x, 0) for x in labels] for i in ids])
            P = np.clip(P, 1e-4, None)
            P /= P.sum(1, keepdims=True)
            pick = P.argmax(1)
            if task in BANK:
                fraud = labels.index("FRAUD")
                rule = np.where(P[:, fraud] >= FRAUD_LIMIT, fraud, pick)
                if m == "ours":
                    pick = rule
            ok = right[m, task] = pick == truth
            e = {"right": int(ok.sum()), "n": len(ids), "range": wilson(int(ok.sum()), len(ids)),
                 "brier": float(((P - np.eye(len(labels))[truth]) ** 2).sum(1).mean()),
                 "log_loss": float(-np.log(P[np.arange(len(ids)), truth]).mean()),
                 "sure": int((P.max(1) >= .85).sum()), "sure_but_wrong": int(((P.max(1) >= .85) & ~ok).sum()),
                 "automatic": automatic({i: (labels[a], c) for i, a, c in zip(ids, pick, P.max(1))}, A[task]),
                 "milliseconds": round(float(np.median([rows[task, i]["s"] for i in ids])) * 1000)}
            if task in BANK:
                scam = truth == fraud
                e |= {"fraud": [int((pick[scam] == fraud).sum()), int(scam.sum())], "false_alarms": int((pick[~scam] == fraud).sum()),
                      "fraud_with_our_rule": [int((rule[scam] == fraud).sum()), int((rule[~scam] == fraud).sum())],
                      "fraud_order": auroc(P[:, fraud], scam)}
            scores.setdefault(m, {})[task] = e
    for m in scores:
        for task, e in scores[m].items():
            if m != "ours" and ("ours", task) in right:
                e["chance_if_equal_to_ours"] = same(right["ours", task], right[m, task])
    for task in TASKS:
        rows = {m: s[task] for m, s in scores.items() if task in s}
        print(f"\n{TASKS.get(task)}")
        for m, e in sorted(rows.items(), key=lambda x: -x[1]["right"]):
            print(f"  {m:34}{e['right']:4}/{e['n']} ({e['range'][0]:.0%}-{e['range'][1]:.0%}) brier {e['brier']:.3f} logloss {e['log_loss']:.3f} sure {e['sure']:3} wrong {e['sure_but_wrong']:2} auto {e['automatic']} {e['milliseconds']:5} ms"
                  + (f" fraud {e['fraud']} alarms {e['false_alarms']} rule {e['fraud_with_our_rule']} order {e['fraud_order']:.3f}" if "fraud" in e else "") + (f" p={e['chance_if_equal_to_ours']:.3f}" if "chance_if_equal_to_ours" in e else ""))
    json.dump(scores, open(B / "results/system_one.json", "w"), indent=1)


if __name__ == "__main__":
    run_ours() if "--ours" in sys.argv else main()
