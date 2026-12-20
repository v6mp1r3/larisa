"""Score every answer file and print the tables of benchmark/README.md.

    .venv/bin/python -m benchmark.score
"""
import json
import re
from pathlib import Path

import numpy as np

B = Path(__file__).parent
DL = B.parent / "out/bench"
HERE = DL if (DL / "questions.json").exists() else B  # with the private messages, if this computer has them
Q, A = [json.load(open(HERE / f"{n}.json", encoding="utf-8")) for n in ("questions", "answers")]
NAMES = {
    "ours_new": "**Ours, the new decision model**", "qwen_local": "Qwen3.6-27B, offline on our Mac (its teacher)",
    "ours": "Ours, the first router", "ours, 10 examples": "First router, 10 examples per category",
    "opus": "Claude Opus 5.5", "sonnet": "Claude Sonnet 5.5", "haiku": "Claude Haiku 5.5",
    "nemotron-3.5-super-vl-120b-a12b": "Nemotron 3.5 Super 120B", "nemotron-3.5-lightning-30b-a3b": "Nemotron 3.5 Lightning 30B",
    "inkling-2-small": "Inkling 2 Small", "inkling-2-mini": "Inkling 2 Mini",
    "nemotron-3-nano-omni-30b-a3b-reasoning": "Nemotron 3 Nano Omni 30B", "laguna-xs-2.1": "Laguna XS 2.1"}
TASKS = {"bank_mixed": "Bank, mixed", "bank_ro": "Bank, Romanian", "bank_ru": "Bank, Russian", "bank_real": "Bank, 40 real",
         "town": "Town hall, mixed", "massive_ro": "Voice commands, Romanian", "banking77_en": "BANKING77, English"}


def parse(raw, labels):
    """(category, confidence): the last category named in the answer, and the number after it."""
    found = list(re.finditer("|".join(sorted(map(re.escape, labels), key=len, reverse=True)), raw or "", re.I))
    if not found:
        return None, 0
    number = re.search(r"\d{1,3}", raw[found[-1].end():])
    return next(x for x in labels if x.lower() == found[-1].group().lower()), min(100, int(number.group())) if number else 50


def wilson(k, n, z=1.96):
    p = k / n
    middle, half = p + z * z / 2 / n, z * np.sqrt(p * (1 - p) / n + z * z / 4 / n / n)
    return float((middle - half) / (1 + z * z / n)), float((middle + half) / (1 + z * z / n))


def automatic(answers, truth):
    """Most messages that can go out automatically with at most 5% mistakes. The limit is chosen on the same data for everyone."""
    sure = np.array([answers[i][1] for i in truth], float)
    right = np.array([answers[i][0] == truth[i][1] for i in truth])
    options = [(int((sure >= t).sum()), int((~right[sure >= t]).sum())) for t in np.unique(sure)]
    return max([o for o in options if o[1] <= .05 * o[0]], default=(0, 0))


def collect():
    result = {}
    for name in ("ours.json", "qwen_local.json"):
        result |= json.load(open((DL if (DL / name).exists() else B / "results") / name, encoding="utf-8"))
    speed = {}
    for folder in (B / "results", DL):
        for m in ("opus", "sonnet", "haiku"):
            for f in (folder / "claude" / m).glob("*.txt"):
                if f.stem in Q:
                    rows = [line.split(None, 1) for line in f.read_text(encoding="utf-8").splitlines() if line.strip()]
                    result.setdefault(m, {})[f.stem] = {i: parse(rest, Q[f.stem]["labels"]) for i, rest in rows}
        for f in (folder / "nvidia").glob("*.jsonl"):
            for x in map(json.loads, open(f, encoding="utf-8")):
                if x["task"] in Q:
                    result.setdefault(f.stem, {}).setdefault(x["task"], {})[x["id"]] = parse(x["raw"], Q[x["task"]]["labels"])
                    speed.setdefault(f.stem, {})[x["task"], x["id"]] = x["s"]
    return result, {m: round(float(np.median(list(v.values()))), 1) for m, v in speed.items()}


def main():
    result, speed = collect()
    scores = {}
    for m, tasks in result.items():
        for k, answers in tasks.items():
            truth = A[k]
            if len(answers) < len(truth):
                continue
            right = sum(answers[i][0] == truth[i][1] for i in truth)
            e = {"right": right, "n": len(truth), "range": wilson(right, len(truth)), "automatic": automatic(answers, truth)}
            if k.startswith("bank_"):
                fraud = [i for i in truth if truth[i][1] == "FRAUD"]
                e["fraud"] = [sum(answers[i][0] == "FRAUD" for i in fraud), len(fraud)]
                e["false_alarms"] = sum(answers[i][0] == "FRAUD" for i in truth if truth[i][1] != "FRAUD")
            scores.setdefault(m, {})[k] = e
    order = [m for m in NAMES if m in scores]
    print("| Model |" + "".join(f" {TASKS[k]} |" for k in TASKS if k in Q) + "\n|---|" + "---|" * len(Q))
    for m in order:
        cells = [f"{scores[m][k]['right'] / scores[m][k]['n']:.0%} ({scores[m][k]['right']}/{scores[m][k]['n']})" if k in scores[m] else "–" for k in TASKS if k in Q]
        print(f"| {NAMES[m]} | " + " | ".join(cells) + " |")
    bank = [k for k in ("bank_mixed", "bank_real") if k in Q]
    print("\n| Model |" + "".join(f" Fraud caught, {TASKS[k][6:]} | False alarms | Automatic with at most 5% mistakes |" for k in bank) + "\n|---|" + "---|---|---|" * len(bank))
    for m in order:
        if all(k in scores[m] for k in bank):
            print(f"| {NAMES[m]} | " + " | ".join(f"{e['fraud'][0]} of {e['fraud'][1]} | {e['false_alarms']} | {e['automatic'][0]} of {e['n']}" for e in (scores[m][k] for k in bank)) + " |")
    print("\nmiddle time per answer, seconds:", speed)
    (B / "results").mkdir(exist_ok=True)
    json.dump({"scores": scores, "seconds": speed}, open(B / "results/scores.json", "w"), indent=1)


if __name__ == "__main__":
    main()
