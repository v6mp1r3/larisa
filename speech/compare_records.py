"""Compare speech models on our own mixed Romanian-Russian recordings (records/labels.csv).

    .venv/bin/python -m speech.compare_records

Scores:
- WER / CER        strict: карточка heard as "cartocica" is an error
- lenient CER      both sides turned into plain Latin first: only the sound counts
- Russian words    share of Cyrillic words in the text that appear in the transcript (strict / by sound)
- routing          department from the transcript. The router never trained on the phrase it is scored on.
"""
import argparse
import csv
import re
from collections import Counter

import numpy as np

from speech.audio import load_audio
from speech.models import RATE, Speech
from speech.polish import TO_LATIN
from speech.score import clean, errors

HINT = "Client la bancă: карточка, счёт, перевод, деньги, приложение, пароль, взнос, выписка, срочно, короче."
SETUPS = {  # name: (model, language, hint)
    "whisper ro": ("whisper", "ro", None),
    "whisper ro+hint": ("whisper", "ro", HINT),
    "whisper ru": ("whisper", "ru", None),
    "frapiz ro": ("frapiz", "ro", None),
    "frapiz ro+hint": ("frapiz", "ro", HINT),
    "parakeet": ("parakeet", None, None),
}


def sound(text):
    return clean(text).translate(TO_LATIN)


def near(a, b):
    """Same word by sound, allowing about one wrong letter in four."""
    d = np.arange(len(b) + 1)
    for i, x in enumerate(a, 1):
        prev, d[0] = d[0], i
        for j, y in enumerate(b, 1):
            prev, d[j] = d[j], min(d[j] + 1, d[j - 1] + 1, prev + (x != y))
    return d[-1] <= len(a) // 4


def russian_hits(reference, hypothesis):
    words = re.findall(r"[а-яё]+", clean(reference))
    have, heard = Counter(clean(hypothesis).split()), sound(hypothesis).split()
    strict = sum(min(n, have[w]) for w, n in Counter(words).items())
    return len(words), strict, sum(any(near(sound(w), h) for h in heard) for w in words)


def routing(rows, transcripts):
    """{setup: [was the department right, per recording]}, None for texts that are not bank requests.

    Folds are made over phrases, not recordings: the router never trained on the phrase it is
    scored on, not even when another person read it.
    """
    from sklearn.model_selection import StratifiedKFold

    from router.common import DEPARTMENTS, embed
    from router.train import classifier, decide

    phrases = sorted({(r["text"], r["department"]) for r in rows if r["department"] in DEPARTMENTS})
    texts, y = [t for t, _ in phrases], np.array([d for _, d in phrases])
    X = embed(texts)
    said = {k: embed([t or " " for t in v]) for k, v in transcripts.items()}
    said["exact text"] = embed([r["text"] for r in rows])
    guess = {k: [None] * len(rows) for k in said}
    for train, test in StratifiedKFold(5, shuffle=True, random_state=0).split(X, y):
        m = classifier().fit(X[train], y[train])
        unseen = {texts[i] for i in test}
        idx = [i for i, r in enumerate(rows) if r["text"] in unseen]
        for k, V in said.items():
            for i, d in zip(idx, decide(m.predict_proba(V[idx]), m.classes_)):
                guess[k][i] = str(d)
    return guess


def report(rows, out, guess, speed):
    bank = [i for i, r in enumerate(rows) if guess["exact text"][i]]
    scam = [i for i in bank if rows[i]["department"] == "FRAUD"]
    print(f"{'setup':16} {'WER':>6} {'CER':>6} {'sound CER':>9} {'Russian strict':>14} {'by sound':>8} {'loops':>5} {'routing':>12} {'fraud':>6} {'speed':>6}")
    for s in guess:
        right = sum(guess[s][i] == rows[i]["department"] for i in bank)
        tail = f"{right:4}/{len(bank)} {right / len(bank):4.0%} {sum(guess[s][i] == 'FRAUD' for i in scam):3}/{len(scam)}"
        if s not in out:
            print(f"{s:16} {'':52} {tail}")
            continue
        pairs = [(r["text"], t) for r, t in zip(rows, out[s])]
        e = np.array([errors(r, t) for r, t in pairs]).sum(0)
        c = np.array([errors(sound(r), sound(t))[2:] for r, t in pairs]).sum(0)
        k = np.array([russian_hits(r, t) for r, t in pairs]).sum(0)
        loops = sum(len(t) > 2 * len(r) for r, t in pairs)
        print(f"{s:16} {e[0] / e[1]:6.1%} {e[2] / e[3]:6.1%} {c[0] / c[1]:9.1%} {k[1] / k[0]:14.1%} {k[2] / k[0]:8.1%} {loops:5} {tail} {speed[s]:6.3f}")


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--setups", nargs="+", default=list(SETUPS))
    a = p.parse_args()
    with open("records/labels.csv", encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    waves = [load_audio("records/" + r["file"]) for r in rows]
    audio = sum(map(len, waves)) / RATE
    print(f"{len(rows)} recordings, {audio / 60:.1f} min, {len({r['speaker'] for r in rows})} speaker(s)")
    out, speed, loaded = {}, {}, None
    for s in a.setups:
        name, language, hint = SETUPS[s]
        if loaded is None or loaded.name != name:
            loaded = Speech(name)
        loaded.transcribe(waves[:1], language)
        texts, total = [], 0.0
        for i in range(0, len(waves), 8):
            t, sec = loaded.transcribe(waves[i:i + 8], language, hint)
            texts, total = texts + t, total + sec
        out[s], speed[s] = texts, total / audio
        print("done", s, flush=True)
    guess = routing(rows, out)
    people = sorted({r["speaker"] for r in rows})
    for who in people + (["everyone"] if len(people) > 1 else []):
        idx = [i for i, r in enumerate(rows) if who in (r["speaker"], "everyone")]
        pick = lambda d: {k: [v[i] for i in idx] for k, v in d.items()}
        print(f"\n{who}: {len(idx)} recordings")
        report([rows[i] for i in idx], pick(out), pick(guess), speed)
    with open("records/transcripts.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["file", "text", *out])
        w.writerows([r["file"], r["text"], *(t[i] for t in out.values())] for i, r in enumerate(rows))


if __name__ == "__main__":
    main()
