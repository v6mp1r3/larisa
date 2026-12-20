"""Our decision model on every test.

    .venv/bin/python -W ignore -m benchmark.run_ours

Bank phrases: never scored by a router that trained on that phrase, its translations or a near copy."""
import csv, json, time
from pathlib import Path
import numpy as np
from sklearn.model_selection import StratifiedKFold
from cleanup.normalize import normalize
from router.common import embed, load_recording_texts
from router.train import NEAR_COPY, classifier, decide, load_generated
from router import own
from router.route import _backup
B = Path(__file__).parent; DL = B.parent / 'out/bench'; Q, A = [json.load(open((DL if (DL / f'{n}.json').exists() else B) / f'{n}.json', encoding='utf-8')) for n in ('questions', 'answers')]; out = {}
codes, y, tx = map(np.array, zip(*load_recording_texts())); gid, gy, gt = map(np.array, zip(*load_generated())); X, G = embed(list(tx)), embed(list(gt)); lab = np.array(sorted(set(y)))
def rows(k): return [(i, t, *A[k][i]) for i, t in Q[k]['items']]
def put(name, k, ids, P, L, fraud=False):
    d = decide(P, L) if fraud else np.array(L)[P.argmax(1)]
    out.setdefault(name, {})[k] = {i: [str(p), round(float(c) * 100, 2)] for i, p, c in zip(ids, d, P.max(1))}
# bank, three languages
pos = {c: n for n, c in enumerate(codes)}; E = {}
for k in ('bank_mixed', 'bank_ro', 'bank_ru'):
    r = rows(k); M = np.zeros_like(X); M[[pos[c] for _, _, c, _ in r]] = embed([t for _, t, _, _ in r]); E[k] = M
near = np.max([G @ M.T for M in E.values()], 0) >= NEAR_COPY; S = {k: np.zeros((5, len(y), len(lab))) for k in E}; base = {k: np.zeros((5, len(y), len(lab))) for k in E}
for s in range(5):
    for tr, te in StratifiedKFold(5, shuffle=True, random_state=s).split(X, y):
        u = ~np.isin(gid, np.unique(gid[near[:, te].any(1)])); m = classifier().fit(np.vstack([X[tr], G[u]]), np.r_[y[tr], gy[u]])
        for k in E: S[k][s][te] = m.predict_proba(E[k][te])
for k in E:
    r = rows(k); ix = [pos[c] for _, _, c, _ in r]; put('ours', k, [i for i, *_ in r], S[k].mean(0)[ix], lab, True)
    print(k, 'mean of 5 shuffles', round(np.mean([(decide(S[k][s], lab) == y).mean() for s in range(5)]), 4))
# real messages: the shipped router
if 'bank_real' in Q:
    r = rows('bank_real'); old = _backup()['model']; put('ours', 'bank_real', [i for i, *_ in r], old.predict_proba(embed([t for _, t, _, _ in r])), old.classes_, True)
# the new decision model: it never trained on a message close to any of these
for k in ('bank_mixed', 'bank_ro', 'bank_ru', 'bank_real'):
    if k in Q:
        r = rows(k); P = np.array([[p[d] for d in lab] for p in own.probabilities([normalize(t) for _, t, _, _ in r])]); put('ours_new', k, [i for i, *_ in r], P, lab, True)
# town hall: only these 64 messages exist, so 8-fold: learns from 7 per category
r = rows('town'); V = embed([t for _, t, _, _ in r]); ty = np.array([a for *_, a in r]); L = np.array(sorted(set(ty))); P = np.zeros((5, len(r), len(L)))
for s in range(5):
    for tr, te in StratifiedKFold(8, shuffle=True, random_state=s).split(V, ty): P[s][te] = classifier().fit(V[tr], ty[tr]).predict_proba(V[te])
put('ours', 'town', [i for i, *_ in r], P.mean(0), L)
# public sets: same recipe, their own training data (and a version with 10 examples per category)
def public(k, train):
    r = rows(k); V = embed([t for _, t, _, _ in r]); Y = np.array([c for _, c in train]); t0 = time.time(); Z = embed([t for t, _ in train]); print(k, len(train), 'training texts, embedded in', round(time.time() - t0), 's')
    t0 = time.time(); m = classifier().fit(Z, Y); print('  classifier trained in', round(time.time() - t0, 1), 's'); put('ours', k, [i for i, *_ in r], m.predict_proba(V), m.classes_)
    rng = np.random.default_rng(0); acc = []
    for n in range(5):
        ix = np.concatenate([rng.permutation(np.where(Y == c)[0])[:10] for c in np.unique(Y)]); m = classifier().fit(Z[ix], Y[ix]); p = m.predict_proba(V); acc.append(np.mean(m.classes_[p.argmax(1)] == np.array([a for *_, a in r])))
        if n == 0: put('ours, 10 examples', k, [i for i, *_ in r], p, m.classes_)
    print('  10 per category, 5 draws:', np.round(acc, 3))
m = [json.loads(l) for l in open(DL / 'ro-RO.jsonl', encoding='utf-8')]; public('massive_ro', [(x['utt'], x['intent']) for x in m if x['partition'] == 'train'])
public('banking77_en', [(x['text'].strip(), x['category']) for x in csv.DictReader(open(DL / 'bank77_train.csv', encoding='utf-8'))])
json.dump(out, open(DL / 'ours.json', 'w'), ensure_ascii=False)
json.dump({n: {k: v for k, v in d.items() if k != 'bank_real'} for n, d in out.items()}, open(B / 'results/ours.json', 'w'), ensure_ascii=False)
for k in Q:
    for n in out:
        if k in out[n]: print(f"{k:14}{n:20}{sum(out[n][k][i][0] == A[k][i][1] for i in A[k])}/{len(A[k])}")
