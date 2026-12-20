"""route(text): which department should handle this message?

    .venv/bin/python -m router.route "Короче, am uitat пин-код"

DECISION_MODEL chooses the model:
  jev (default on this branch)  our Jev-style model, router/system_one.py, chooses the department; own decides about fraud
  own                           our specialist for the 8 departments, router/own.py. More often right, and faster
If the chosen file is missing, the other one takes over, then the first, simpler router (router/train.py).
which_model() says which one is used.
"""
import os
import sys
import warnings
from functools import lru_cache

import joblib

from router import own, system_one
from router.common import MODEL_FILE, cleanup_version, embed, embed_pairs

FRAUD_LIMIT = 0.20  # above this, fraud wins even if another department scores higher


@lru_cache(maxsize=1)
def which_model():
    """"jev", "own" or "backup"."""
    missing = {"own": own.problem(), "jev": "" if system_one.FILE.exists() else f"{system_one.FILE} is missing"}
    wanted = os.getenv("DECISION_MODEL", "jev")
    if wanted not in missing:
        raise ValueError(f"DECISION_MODEL must be jev or own, not {wanted!r}")
    for name in (wanted, *(x for x in missing if x != wanted)):
        if not missing[name]:
            return name
        warnings.warn(f"Not using the {name} model: {missing[name]}", stacklevel=2)
    return "backup"


@lru_cache(maxsize=1)
def _backup():
    if not MODEL_FILE.exists():
        raise FileNotFoundError("No trained router yet. Run: .venv/bin/python -m router.train")
    b = joblib.load(MODEL_FILE)
    if b["cleanup"] != cleanup_version():
        raise RuntimeError("The cleanup code changed after training. Run: .venv/bin/python -m router.train")
    return b


def _jev_with_fraud_guard(text):
    """The Jev-style model chooses the department, the specialist decides about fraud.

    Alone, the Jev-style model missed "someone called from the bank and asked for the card numbers". On our tests this pair
    finds as many scams as the specialist, with no more false alarms (benchmark/README.md).
    """
    probs = system_one.departments(text)
    if own.problem():
        return probs
    fraud = own.probabilities([text])[0]["FRAUD"]
    others = sum(p for d, p in probs.items() if d != "FRAUD") or 1e-9
    return {d: fraud if d == "FRAUD" else p / others * (1 - fraud) for d, p in probs.items()}


def _scores(text, also):
    """({department: probability}, limit above which the answer is sure, fraud limit)"""
    if which_model() == "jev":
        return _jev_with_fraud_guard(text), system_one.info()["bank_limit"], FRAUD_LIMIT
    if which_model() == "own":
        return own.probabilities([text])[0], own.info()["limit"], FRAUD_LIMIT
    b = _backup()
    vector = embed_pairs([text], [also]) if also else embed([text])
    probs = {c: float(p) for c, p in zip(b["model"].classes_, b["model"].predict_proba(vector)[0])}
    return probs, b["threshold_speech"] if also else b["threshold"], b["fraud_limit"]


def route(text: str, also: str = "") -> dict:
    """{"department", "probability", "all", "action"} as agreed in docs/plans/README.md.

    also: a second transcript of the same recording. Only the backup router uses it.
    """
    text, also = text.strip() or also.strip(), also.strip() if text.strip() else ""
    if not text:  # silence: never guess
        return {"department": "HUMAN", "probability": 0.0, "all": {}, "action": "human"}
    probs, limit, fraud_limit = _scores(text, also)
    best = max(probs, key=probs.get)
    department = "FRAUD" if probs["FRAUD"] >= fraud_limit else best
    sure = department == best and probs[best] >= limit
    return {
        "department": department,
        "probability": probs[department],
        "all": probs,
        "action": "auto" if sure and department != "HUMAN" else "human",
    }


if __name__ == "__main__":
    r = route(" ".join(sys.argv[1:]))
    print(f"{r['department']}  {r['probability']:.0%}  action: {r['action']}  ({which_model()} model)")
    for k, v in sorted(r["all"].items(), key=lambda kv: -kv[1])[:3]:
        print(f"  {k:9} {v:.0%}")
