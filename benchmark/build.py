"""Build the benchmark: shuffled questions, with the answers kept in a separate file.

    .venv/bin/python -m benchmark.build

Needs two public datasets in out/bench/ (not in git):
  MASSIVE 1.1  https://amazon-massive-nlu-dataset.s3.amazonaws.com/amazon-massive-dataset-1.1.tar.gz  -> ro-RO.jsonl
  BANKING77    https://github.com/PolyAI-LDN/task-specific-datasets  banking_data/train.csv, test.csv  -> bank77_train.csv, bank77_test.csv
The 40 real messages are private. They are included only if records/real_messages.csv exists on this computer.
"""
import csv, json, random, re
from pathlib import Path
from router.common import DEPARTMENTS, load_recording_texts
B = Path(__file__).parent; DL = B.parent / 'out/bench'; REAL = B.parent / 'records/real_messages.csv'; rng = random.Random(2026); T = {}
rec = load_recording_texts(); pair = {l.split('|')[0]: l.strip().split('|')[1:] for l in open(B / 'bank_ro_ru.txt', encoding='utf-8')}; assert set(pair) == {c for c, _, _ in rec}
assert not any(re.search('[а-яё]', v[0], re.I) for v in pair.values()) and not any(re.search('[a-zăâîșț]{4,}', v[1], re.I) and 'IBAN' not in v[1] for v in pair.values()), 'language leak'
T['bank_mixed'] = [(c, t, d) for c, d, t in rec]; T['bank_ro'] = [(c, pair[c][0], d) for c, d, _ in rec]; T['bank_ru'] = [(c, pair[c][1], d) for c, d, _ in rec]
names = {'Jora': 'Vasea', 'Marinela': 'Silvia', 'Timosa': 'Colea', 'Stefan Voda': 'Causeni'}; real = list(csv.DictReader(open(REAL, encoding='utf-8'))) if REAL.exists() else []
def swap(t):
    for a, b in names.items(): t = t.replace(a, b)
    return t
T['bank_real'] = [(r['card'], swap(r['text']), r['department']) for r in real]; print('names swapped in', sum(swap(r['text']) != r['text'] for r in real))
T['town'] = [(f'T{n:02}', *l.strip().split('|')[::-1]) for n, l in enumerate(open(B / 'town_hall.txt', encoding='utf-8'))]
m = [json.loads(l) for l in open(DL / 'ro-RO.jsonl', encoding='utf-8')]; te = [x for x in m if x['partition'] == 'test']; T['massive_ro'] = [(x['id'], x['utt'], x['intent']) for x in rng.sample(te, 150)]
b = list(csv.DictReader(open(DL / 'bank77_test.csv', encoding='utf-8'))); by = {}
for i, x in enumerate(b): by.setdefault(x['category'], []).append((str(i), x['text'].strip(), x['category']))
T['banking77_en'] = [q for c in sorted(by) for q in rng.sample(by[c], 2)]
bank = "You route messages for a bank in Moldova. Customers write in Romanian, Russian, or a mix of both, often in chat spelling. Choose exactly one department:\n" + '\n'.join(f'{k}: {v}' for k, v in DEPARTMENTS.items()) + "\nRules for unclear cases: a blocked card is CARD. A certificate about a loan is CREDIT. A late salary is TRANSFER. A blocked app login is APP. A statement for an embassy is ACCOUNT. FRAUD wins over every other department."
town = "You route messages for a town hall in Moldova. Residents write in Romanian mixed with Russian. Choose exactly one department:\nCIVIL: birth, marriage, divorce and death certificates, identity card, registered address\nTAX: local taxes and fees, tax certificates\nROADS: streets, snow, street lights, traffic, bus stops, fallen trees\nUTILITIES: water, sewage, heating, rubbish collection\nSCHOOL: kindergartens, schools, children's camps\nSOCIAL: benefits, pensions, disability, help for families and the elderly\nPERMIT: building, land, business and advertising permits\nOTHER: nothing to do with the town hall"
fmt = lambda ex: f"\nAnswer with one line: the name and how sure you are from 0 to 100, for example: {ex} 85. No other text."
li = sorted({x['intent'] for x in m}); lb = sorted(by)
P = {k: bank + fmt('CARD') for k in ('bank_mixed', 'bank_ro', 'bank_ru', 'bank_real')} | {'town': town + fmt('TAX'), 'massive_ro': "You classify requests that people say in Romanian to a voice assistant. Choose exactly one category from this list:\n" + ', '.join(li) + fmt('alarm_set'), 'banking77_en': "You classify questions from customers of an online bank. Choose exactly one category from this list:\n" + ', '.join(lb) + fmt('card_arrival')}
labels = {k: (['CIVIL', 'TAX', 'ROADS', 'UTILITIES', 'SCHOOL', 'SOCIAL', 'PERMIT', 'OTHER'] if k == 'town' else li if k == 'massive_ro' else lb if k == 'banking77_en' else list(DEPARTMENTS)) for k in T}
Q, A = {}, {}
for k, rows in T.items():
    rows = rows[:]; rng.shuffle(rows); Q[k] = {'prompt': P[k], 'labels': labels[k], 'items': [[f'q{n:03}', t] for n, (_, t, _) in enumerate(rows)]}; A[k] = {f'q{n:03}': [c, y] for n, (c, _, y) in enumerate(rows)}
DL.mkdir(parents=True, exist_ok=True)
for name, d in (('questions', Q), ('answers', A)):
    json.dump(d, open(DL / f'{name}.json', 'w', encoding='utf-8'), ensure_ascii=False)  # everything, stays on this computer
    json.dump({k: v for k, v in d.items() if k != 'bank_real'}, open(B / f'{name}.json', 'w', encoding='utf-8'), ensure_ascii=False, indent=0)
print({k: (len(v['items']), len(labels[k])) for k, v in Q.items()}, 'total', sum(len(v['items']) for v in Q.values())); print(P['bank_mixed'])
