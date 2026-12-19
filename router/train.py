"""Train the router (BGE-M3 vectors + logistic regression) and report honest numbers.

    .venv/bin/python -m router.train                 recording texts + all generated messages
    .venv/bin/python -m router.train --open-only     only messages written by an open model
    .venv/bin/python -m router.train --no-generated  only the recording texts

Scores are measured on the recording texts. No phrase is scored by a model that trained on it,
and generated messages that are near copies of a scored phrase are left out of that training too.
"""
import argparse
import csv
import json
from collections import Counter

import joblib
import numpy as np
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import confusion_matrix, f1_score
from sklearn.model_selection import GridSearchCV, StratifiedGroupKFold, StratifiedKFold

from router.common import (DEPARTMENTS, MODEL_FILE, ROOT, cleanup_version, embed, embed_pairs,
                           load_recording_texts)

MAX_ERROR = 0.05  # allowed share of mistakes among automatic answers
FRAUD_LIMIT = 0.20  # above this, fraud wins even if another department scores higher
SPOKEN_WEIGHT = 3  # one real transcript counts as much as three written messages
NEAR_COPY = 0.80  # similarity at which a generated message counts as a copy of a scored phrase


def classifier(alpha=0.03):
    return LogisticRegression(max_iter=5000, class_weight="balanced", alpha=alpha)


def decide(probs, labels):
    """Predicted label per row, with the fraud rule applied."""
    pred = np.array(labels)[probs.argmax(1)]
    pred[probs[:, list(labels).index("FRAUD")] >= FRAUD_LIMIT] = "FRAUD"
    return pred


def choose_threshold(conf, correct):
    """Lowest confidence that keeps errors among accepted answers at or below MAX_ERROR."""
    for t in np.unique(conf):
        kept = conf >= t
        if (~correct[kept]).mean() <= MAX_ERROR:
            return float(t)
    return 1.01  # nothing is safe enough: send everything to a human


def load_generated(open_only=False):
    """(group_id, department, text) from data/messages.jsonl."""
    rows = [json.loads(line) for line in (ROOT / "data" / "messages.jsonl").read_text(encoding="utf-8").splitlines()]
    if open_only:
        with open(ROOT / "data" / "sources.csv", encoding="utf-8") as f:
            keep = {r["group_id"] for r in csv.DictReader(f)
                    if not r["written_by"].startswith("claude") and not r["mixed_rewritten_by"].startswith("claude")}
        rows = [r for r in rows if r["group_id"] in keep]
    return [(r["group_id"], r["department"], r["text"]) for r in rows]


def load_spoken():
    """(speaker, department, exact text, merged transcript, Parakeet transcript), if recordings exist."""
    from speech.polish import polish

    files = [ROOT / "records" / n for n in ("labels.csv", "transcripts.csv")]
    if not all(f.exists() for f in files):
        return []
    labels, heard = [list(csv.DictReader(open(f, encoding="utf-8"))) for f in files]
    heard = {r["file"]: r for r in heard}
    return [(r["speaker"], r["department"], r["text"],
             polish(heard[r["file"]]["frapiz ro"], heard[r["file"]]["parakeet"]), heard[r["file"]]["parakeet"])
            for r in labels if r["file"] in heard and r["department"] in DEPARTMENTS]


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--no-generated", action="store_true")
    p.add_argument("--open-only", action="store_true")
    a = p.parse_args()
    codes, y, texts = map(np.array, zip(*load_recording_texts()))
    X = embed(list(texts))
    labels = np.array(sorted(DEPARTMENTS))
    generated = [] if a.no_generated else load_generated(a.open_only)
    print(f"{len(y)} recording texts + {len(generated)} generated messages, cleanup version: {cleanup_version()}")
    if generated:
        gid, gy, gtext = map(np.array, zip(*generated))
        GX = embed(list(gtext))
        print("generated per department:", dict(Counter(gy.tolist())))
        similar = GX @ X.T >= NEAR_COPY
        groups = np.concatenate([codes, gid])
        search = GridSearchCV(classifier(), {"alpha": [1, 0.3, 0.1, 0.03, 0.01, 0.003]}, scoring="neg_log_loss",
                              cv=StratifiedGroupKFold(4, shuffle=True, random_state=1))
        search.fit(np.vstack([X, GX]), np.concatenate([y, gy]), groups=groups)
    else:
        search = GridSearchCV(classifier(), {"alpha": [1, 0.3, 0.1, 0.03, 0.01, 0.003]}, scoring="neg_log_loss",
                              cv=StratifiedKFold(4, shuffle=True, random_state=1)).fit(X, y)
    alpha = search.best_params_["alpha"]

    def training_rows(train, test):
        if not generated:
            return X[train], y[train]
        copied = np.unique(gid[similar[:, test].any(1)])
        use = ~np.isin(gid, copied)
        return np.vstack([X[train], GX[use]]), np.concatenate([y[train], gy[use]])

    runs = []
    for seed in range(5):
        probs = np.zeros((len(y), len(labels)))
        for train, test in StratifiedKFold(5, shuffle=True, random_state=seed).split(X, y):
            m = classifier(alpha).fit(*training_rows(train, test))
            probs[test] = m.predict_proba(X[test])
        runs.append(probs)
        pred = decide(probs, labels)
        print(f"  shuffle {seed}: accuracy {(pred == y).mean():.1%}, macro-F1 {f1_score(y, pred, average='macro'):.3f}")
    probs = np.mean(runs, axis=0)  # used only to pick the threshold and to list mistakes
    plain, pred = labels[probs.argmax(1)], decide(probs, labels)
    fraud = y == "FRAUD"
    for name, q in (("without fraud rule", plain), ("with fraud rule", pred)):
        print(f"{name}: {(q == y).sum()}/{len(y)} = {(q == y).mean():.1%}, "
              f"fraud caught {(q[fraud] == 'FRAUD').sum()}/{fraud.sum()}, false fraud alarms {(q[~fraud] == 'FRAUD').sum()}")

    conf, ok = probs.max(1), pred == y
    threshold = choose_threshold(conf, ok)
    auto = conf >= threshold
    print(f"Provisional threshold {threshold:.2f}: {auto.mean():.0%} automatic, {(~ok[auto]).sum()} wrong of {auto.sum()}")
    print("Rows = correct, columns = predicted:", *labels)
    for lab, row in zip(labels, confusion_matrix(y, pred, labels=labels)):
        print(f"  {lab:9}", *(f"{v:3}" for v in row))
    for i in np.where(~ok)[0]:
        print(f"  WRONG {codes[i]} -> {pred[i]} ({conf[i]:.2f}): {texts[i][:90]}")

    # Spoken messages: transcripts with mistakes
    A = X if not generated else np.vstack([X, GX])
    b, w = (y if not generated else np.concatenate([y, gy])), np.ones(len(A))
    threshold_speech, spoken = 1.01, load_spoken()  # without recordings, every spoken message goes to a human
    if spoken:
        who, sy, said, first, second = map(np.array, zip(*spoken))
        SX = embed_pairs(list(first), list(second))
        runs = []
        for seed in range(5):
            probs = np.zeros((len(sy), len(labels)))
            for train, test in StratifiedKFold(5, shuffle=True, random_state=seed).split(X, y):
                RX, ry = training_rows(train, test)
                held = np.isin(said, texts[test])
                for person in np.unique(who):  # scored on a phrase AND a voice the router never saw
                    use, score = ~held & (who != person), held & (who == person)
                    m = classifier(alpha).fit(np.vstack([RX, SX[use]]), np.concatenate([ry, sy[use]]),
                                              sample_weight=np.r_[np.ones(len(RX)), np.full(use.sum(), SPOKEN_WEIGHT)])
                    probs[score] = m.predict_proba(SX[score])
            runs.append(probs)
            pred = decide(probs, labels)
            print(f"  spoken, shuffle {seed}: accuracy {(pred == sy).mean():.1%}")
        probs = np.mean(runs, axis=0)
        pred, conf, scam = decide(probs, labels), probs.max(1), sy == "FRAUD"
        threshold_speech = choose_threshold(conf, pred == sy)
        auto = conf >= threshold_speech
        print(f"spoken: {(pred == sy).sum()}/{len(sy)} = {(pred == sy).mean():.1%}, fraud caught "
              f"{(pred[scam] == 'FRAUD').sum()}/{scam.sum()}, false fraud alarms {(pred[~scam] == 'FRAUD').sum()}")
        print(f"Provisional spoken threshold {threshold_speech:.2f}: {auto.mean():.0%} automatic, "
              f"{(pred != sy)[auto].sum()} wrong of {auto.sum()}")
        A, b, w = np.vstack([A, SX]), np.concatenate([b, sy]), np.r_[w, np.full(len(sy), SPOKEN_WEIGHT)]
    final = classifier(alpha).fit(A, b, sample_weight=w)

    joblib.dump({"model": final, "threshold": threshold,
                 "threshold_speech": threshold_speech, "fraud_limit": FRAUD_LIMIT,
                 "cleanup": cleanup_version(), "trained_on": len(b)}, MODEL_FILE)
    print("saved", MODEL_FILE.name, "alpha =", alpha)


if __name__ == "__main__":
    main()
