"""Step 1: Qwen3.6-27B writes training messages, offline, in LM Studio (MLX, the faster choice for writing).

    lms server start --port 1234
    lms load qwen/qwen3.6-27b -c 4096 --parallel 4 --gpu max --identifier teacher -y
    .venv/bin/python -m router.teach.write            about 45 minutes on an M1 Pro, can be stopped and continued

Qwen never sees the 115 phrases or the real messages. Its examples of mixed language are our small-talk phrases.
It drifts off topic in one message out of five, so judge.py decides the department, not this request.
"""
import json, random, re, sys, threading, time, urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from data.latin import to_latin
from router.common import RECORDING_FILE, ROOT

OUT = ROOT / 'out/decision/written.jsonl'
TOPICS = {
 'CARD': ['card lost or left somewhere', 'card stolen or found by someone else, wants it blocked', 'ATM kept the card', 'forgot the PIN or typed it wrong', 'card expired, when does the new one come', 'wants a new or second card, asks price and time', 'card does not work in the shop although there is money', 'contactless stopped working', 'card bent, broken or scratched', 'wants a higher or lower limit on the card', 'will travel abroad, will the card work there', 'how to activate a card just received', 'a card for a child or for a parent', 'ATM gave no money but the amount was taken', 'which card is best for salary or pension'],
 'CREDIT': ['wants a loan for a car, a flat, repairs or a wedding', 'asks the interest rate', 'wants to repay early', 'cannot pay this month, asks for a delay', 'loan refused, asks why', 'missed an instalment, is there a penalty', 'works abroad or without papers, can they get a loan', 'guarantor for somebody else', 'wants to buy a phone or fridge in instalments', 'got a message about a debt but has already paid', 'needs a paper that the loan is closed', 'wants to combine several loans', 'how much per month for a certain sum', 'mortgage, first payment', 'which documents for a loan'],
 'TRANSFER': ['money sent to a relative has not arrived', 'salary or pension is late', 'sent money to the wrong person or number', 'wants to cancel a payment', 'fee for sending money abroad', 'relative sends money from abroad, how to receive it', 'paid a bill twice by mistake', 'shop charged twice for one purchase', 'refund from a shop has not come', 'payment is pending for days', 'wants to pay rent, electricity or kindergarten', 'automatic monthly payment', 'sending by phone number', 'daily limit for sending', 'needs a receipt for a payment'],
 'APP': ['cannot log in', 'forgot the password', 'SMS code does not come', 'app closes or freezes after an update', 'new phone, how to move the app', 'changed phone number and cannot enter', 'app shows an old balance', 'error when paying in the app', 'fingerprint or face does not work', 'wants another language in the app', 'too many notifications', 'where in the app to find something', 'blocked after several attempts', 'app says there is no internet', 'app is slow or will not install'],
 'FRAUD': ['caller says he is from the bank and asks for a code', 'already told somebody the SMS code', 'clicked a link and typed the card data', 'payment on the card they did not make', 'money disappeared at night', 'somebody took a loan in their name', 'buyer on a sales site asks for the card number and the code', 'prize or lottery message', 'promised big profit from investments and then silence', 'relative or friend asks for money by message, maybe hacked', 'caller says the money must be moved to a safe account', 'subscription they never ordered', 'online seller took the money and vanished', 'old parent gave the PIN to a stranger', 'strange email or message that looks like the bank'],
 'ACCOUNT': ['wants to open an account', 'wants to close an account', 'statement for an embassy or another office', 'changed name, passport or address', 'why was a fee taken for the account', 'deposit and its interest', 'account in euro or dollars', 'power of attorney for a relative', 'certificate that they have an account', 'account of a deceased or old relative', 'account for a company', 'savings account for a child', 'deposit has ended, where is the money', 'how much does the account cost per month', 'wants to see where their money went last month'],
 'HUMAN': ['wants a person, not a robot', 'wants an operator who speaks Russian or Romanian', 'angry that nobody calls back', 'wants to make a complaint about an employee', 'has explained the problem many times', 'asks for the manager', 'asks when somebody will call', 'says the robot does not understand', 'complicated matter, wants to explain to a person', 'wants to know where to complain'],
 'NONE': ['wrong number', 'wants a taxi, food or a haircut', 'asks about the weather, football or the bus', 'doctor, pharmacy or hospital', 'water, heating or rubbish at home', 'school or kindergarten matters not about paying', 'something for sale in an advert', 'repair of a car, phone or washing machine', 'chatting with a friend by mistake', 'work or building a house', 'just testing whether it answers', 'shopping list or cooking']}
TALK = re.findall(r'^- \*\*TALK-\d+\*\* (.+)$', RECORDING_FILE.read_text(encoding='utf-8'), re.M)  # small talk, in no test
_r = random.Random(3); CHAT = [to_latin(t, _r).replace('-', '') for t in TALK]
STYLES = {
 'speech': ('Romanian as spoken in Moldova, with Russian words inside the sentence written in Cyrillic', TALK),
 'phone': ('Romanian as spoken in Moldova, typed on a phone: only Latin letters, no diacritics, lower case, Russian words spelled by ear in Latin letters, words glued together, letters missing', CHAT),
 'russian': ('Russian, in Cyrillic, with one or two Romanian words, typed quickly', ['Подскажите, а în ce zile вы работаете?', 'Я уже третий раз пишу, dar nimeni nu răspunde'])}
SYS = 'You write short messages the way ordinary people in Moldova write to a bank. Never use English words. Never mention names, banks, card numbers or jobs. Every message: one or two sentences, a different situation, a different beginning. Write only the messages, one per line.'
def call(body, t=600): return json.load(urllib.request.urlopen(urllib.request.Request('http://127.0.0.1:1234/v1/chat/completions', data=json.dumps(body).encode(), headers={'Content-Type': 'application/json'}), timeout=t))
def job(d, topic, style, seed):
    how, ex = STYLES[style]; q = random.Random(seed); ex = q.sample(ex, min(5, len(ex)))
    note = ' The messages are not about a bank at all; they were sent to the bank by mistake.' if d == 'NONE' else ''
    u = f'Language and spelling: {how}.\nExamples of the language only, not of the topic:\n' + '\n'.join(ex) + f'\n\nNow write 10 messages about this: {topic}.{note}'
    r = call({'messages': [{'role': 'system', 'content': SYS}, {'role': 'user', 'content': u}], 'max_tokens': 600, 'temperature': 0.9, 'top_p': .95, 'seed': seed, 'model': 'teacher', 'reasoning_effort': 'none'})
    rows = [re.sub(r'^\s*(?:\d+[.)]|[-*•])\s*', '', l).strip(' "„”«»') for l in (r['choices'][0]['message']['content'] or '').splitlines()]
    return [{'want': d, 'topic': topic, 'style': style, 'text': l} for l in rows if 6 < len(l) < 600], r['usage']['completion_tokens']
def jobs():
    out = []; rng = random.Random(11)
    for d, ts in TOPICS.items():
        n = 21; combos = [(t, s) for t in ts for s in STYLES]; rng.shuffle(combos); out += [(d, t, s, 1000 * len(out) + i) for i, (t, s) in enumerate(combos[:n])]
    rng.shuffle(out); return out
if __name__ == '__main__':
    J = jobs(); done = {(x['want'], x['topic'], x['style']) for x in map(json.loads, open(OUT, encoding='utf-8'))} if OUT.exists() else set(); J = [j for j in J if j[:3] not in done]; N = int(sys.argv[1]) if len(sys.argv) > 1 else len(J); lock = threading.Lock(); t0 = time.time(); tot = [0, 0]
    def go(j):
        try: rows, tok = job(*j)
        except Exception as e: print('failed', type(e).__name__, flush=True); return
        with lock: open(OUT, 'a', encoding='utf-8').write(''.join(json.dumps(r, ensure_ascii=False) + '\n' for r in rows)); tot[0] += len(rows); tot[1] += tok
    with ThreadPoolExecutor(4) as p: list(p.map(go, J[:N]))
    print(f'{tot[0]} messages, {tot[1]} tokens, {time.time() - t0:.0f} s, {tot[1] / (time.time() - t0):.1f} tokens/s; {len(jobs())} prompts in all')
