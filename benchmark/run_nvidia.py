"""Ask models hosted by NVIDIA. Sends the questions online: only invented or public messages, or with the authors' agreement.

    .venv/bin/python -m benchmark.run_nvidia 4 nvidia/nemotron-3.5-super-vl-120b-a12b ...

Needs NVIDIA_API_KEY in .env. Answers are saved as they arrive, so it can be stopped and continued. NVIDIA limits
requests per account: 750 questions to one model took from 10 minutes to over an hour.
"""
import json, re, sys, threading, time, urllib.request, urllib.error
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
B = Path(__file__).parent; DL = B.parent / 'out/bench'; Q = json.load(open((DL if (DL / 'questions.json').exists() else B) / 'questions.json', encoding='utf-8')); (DL / 'nvidia').mkdir(parents=True, exist_ok=True)
key = next(l.split('=', 1)[1].strip().strip('"\'') for l in open(B.parent / '.env') if l.startswith('NVIDIA_API_KEY'))
def ask(m, prompt, text, t=120):
    body = {'model': m, 'messages': [{'role': 'system', 'content': prompt}, {'role': 'user', 'content': text}], 'max_tokens': 3000, 'temperature': 0}
    r = urllib.request.Request('https://integrate.api.nvidia.com/v1/chat/completions', data=json.dumps(body).encode(), headers={'Authorization': 'Bearer ' + key, 'Content-Type': 'application/json'}); s = time.time(); d = json.load(urllib.request.urlopen(r, timeout=t)); c = d['choices'][0]
    return c['message'].get('content') or '', round(time.time() - s, 2), d['usage'].get('completion_tokens'), c['finish_reason']
def run(m, workers):
    f = DL / 'nvidia' / (m.split('/')[1] + '.jsonl'); done = {(x['task'], x['id']) for x in map(json.loads, open(f, encoding='utf-8'))} if f.exists() else set(); lock = threading.Lock(); pause = [0.0]; fails = [0]
    todo = [(k, i, t) for k in Q for i, t in Q[k]['items'] if (k, i) not in done]
    def one(x):
        k, i, t = x
        for n in range(8):
            if fails[0] > 60: return
            time.sleep(max(0, pause[0] - time.time()))
            try: c, s, n_tok, why = ask(m, Q[k]['prompt'], t)
            except urllib.error.HTTPError as e:
                if e.code == 429: pause[0] = time.time() + 8 * (n + 1)
                else: fails[0] += 1; time.sleep(3)
                continue
            except Exception: fails[0] += 1; time.sleep(3); continue
            fails[0] = 0
            with lock: open(f, 'a', encoding='utf-8').write(json.dumps({'task': k, 'id': i, 'raw': c, 's': s, 'tok': n_tok, 'why': why}, ensure_ascii=False) + '\n')
            return
    with ThreadPoolExecutor(workers) as p: list(p.map(one, todo))
    print(m, 'answered', sum(1 for _ in open(f, encoding='utf-8')) if f.exists() else 0, 'of', sum(len(v['items']) for v in Q.values()), 'gave up' if fails[0] > 60 else '', flush=True)
if __name__ == '__main__':
    M = sys.argv[2:]; ts = [threading.Thread(target=run, args=(m, int(sys.argv[1]))) for m in M]; [t.start() for t in ts]; [t.join() for t in ts]
