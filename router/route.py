"""route(text): which department should handle this message?

    .venv/bin/python -m router.route "Короче, am uitat пин-код"

Uses our own trained model (router/own.py). If its file is missing, the first, simpler router
(router/train.py) takes over as a backup and which_model() says so.
"""
import sys
import warnings
from functools import lru_cache

import joblib

from router import own
from router.common import MODEL_FILE, cleanup_version, embed, embed_pairs

FRAUD_LIMIT = 0.20  # above this, fraud wins even if another department scores higher


@lru_cache(maxsize=1)
def which_model():
    """"own" or "backup"."""
    reason = own.problem()
    if reason:
        warnings.warn(f"Using the backup router: {reason}", stacklevel=2)
    return "backup" if reason else "own"


@lru_cache(maxsize=1)
def _backup():
    if not MODEL_FILE.exists():
        raise FileNotFoundError("No trained router yet. Run: .venv/bin/python -m router.train")
    b = joblib.load(MODEL_FILE)
    if b["cleanup"] != cleanup_version():
        raise RuntimeError("The cleanup code changed after training. Run: .venv/bin/python -m router.train")
    return b


def _scores(text, also):
    """({department: probability}, limit above which the answer is sure, fraud limit)"""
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
