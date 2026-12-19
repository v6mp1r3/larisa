"""route(text): which department should handle this message?

    .venv/bin/python -m router.route "Короче, am uitat пин-код"
"""
import sys
from functools import lru_cache

import joblib

from router.common import MODEL_FILE, cleanup_version, embed, embed_pairs


@lru_cache(maxsize=1)
def _bundle():
    if not MODEL_FILE.exists():
        raise FileNotFoundError("No trained router yet. Run: .venv/bin/python -m router.train")
    b = joblib.load(MODEL_FILE)
    if b["cleanup"] != cleanup_version():
        raise RuntimeError("The cleanup code changed after training. Run: .venv/bin/python -m router.train")
    return b


def route(text: str, also: str = "") -> dict:
    """{"department", "probability", "all", "action"} as agreed in docs/plans/README.md.

    also: a second transcript of the same recording. Leave it empty for typed or corrected text.
    Spoken messages have their own confidence threshold, because transcripts contain mistakes.
    """
    text, also = text.strip() or also.strip(), also.strip() if text.strip() else ""
    if not text:  # silence: never guess
        return {"department": "HUMAN", "probability": 0.0, "all": {}, "action": "human"}
    b = _bundle()
    vector = embed_pairs([text], [also]) if also else embed([text])
    threshold = b["threshold_speech"] if also else b["threshold"]
    probs = {c: float(p) for c, p in zip(b["model"].classes_, b["model"].predict_proba(vector)[0])}
    best = max(probs, key=probs.get)
    department = "FRAUD" if probs["FRAUD"] >= b["fraud_limit"] else best
    sure = department == best and probs[best] >= threshold
    return {
        "department": department,
        "probability": probs[department],
        "all": probs,
        "action": "auto" if sure and department != "HUMAN" else "human",
    }


if __name__ == "__main__":
    r = route(" ".join(sys.argv[1:]))
    print(f"{r['department']}  {r['probability']:.0%}  action: {r['action']}")
    for k, v in sorted(r["all"].items(), key=lambda kv: -kv[1])[:3]:
        print(f"  {k:9} {v:.0%}")
