"""Generate data/messages.jsonl with an open model on NVIDIA Build. Standard library only.

    NVIDIA_API_KEY=... python3 data/generate.py --sample    # 5 situations -> data/sample.jsonl
    NVIDIA_API_KEY=... python3 data/generate.py             # all 480 -> data/messages.jsonl

Each finished situation is written at once, so a stopped run continues where it left off.
"""
import argparse
import json
import os
import random
import re
import sys
import threading
import time
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

from latin import to_latin

DATA = Path(__file__).resolve().parent
RECORDING = DATA.parent / "docs/recording/moldovan-texts-to-read.md"
URL = "https://integrate.api.nvidia.com/v1/chat/completions"
MODEL = "qwen/qwen4-35b-a3b"
SECONDS_BETWEEN_REQUESTS = 3.0  # 20 per minute: NVIDIA answered 429 when we sent about 35
PAUSE_AFTER_429 = 45
GIVE_UP_AFTER = 900  # seconds with nothing but 429

DEPARTMENTS = {
    "CARD": "Lost, blocked, swallowed or new bank card",
    "CREDIT": "Loans, instalments, mortgage, including certificates about a loan",
    "TRANSFER": "Payments and transfers the customer DID make, late salary",
    "APP": "Login, password, app and internet banking errors",
    "FRAUD": "Payments the customer did NOT make, scam calls, shared codes",
    "ACCOUNT": "Accounts, statements, personal data, deposits",
    "HUMAN": "Asks for a person, or makes a complaint",
    "NONE": "Nothing to do with the bank",
}
SAMPLE = ["CARD-001", "CARD-010", "CREDIT-003", "TRANSFER-007", "APP-005",
          "FRAUD-005", "FRAUD-002", "ACCOUNT-004", "HUMAN-008", "NONE-008"]
FORMS = ["ro", "ru", "mixed", "mixed_nodiacritics"]

CYRILLIC = re.compile(r"[а-яёА-ЯЁ]")
# Russian words with Romanian endings, as said in Moldova: (stem to look for, example, meaning).
HYBRIDS = [
    ("pogas", "să pogasesc", "to pay off"), ("pereved", "am perevedit", "I transferred"),
    ("zabloc", "s-a zablocat", "it got blocked"), ("razbloc", "să razblocați", "to unblock"),
    ("otmen", "să otmenesc", "to cancel"), ("oform", "am oformit", "I applied for, arranged"),
    ("zakaz", "am zakazat", "I ordered"), ("prover", "să proveriți", "to check"),
    ("popoln", "am popolnit", "I topped up"), ("zavis", "s-a zavisit", "it froze"),
    ("obnov", "am obnovit", "I updated"), ("obnovlenie", "obnovlenie", "an update"),
    ("skaci", "am skacit", "I downloaded"), ("perezvon", "să-mi perezvoniți", "to call me back"),
    ("poluci", "am polucit", "I received"), ("podkliuc", "să podkliuciți", "to switch on"),
    ("otkliuc", "să otkliuciți", "to switch off"), ("zapoln", "am zapolnit", "I filled in"),
    ("otprav", "am otprăvit", "I sent"), ("razobr", "să razobrați", "to sort out"),
    ("poter", "am poterit", "I lost"), ("pereput", "am pereputat", "I mixed up"),
    ("scot", "scotul", "the account; a noun, not a verb"), ("vîpisk", "vîpiska", "a statement"),
]
HYBRID = re.compile(r"\b(?:am |s-a |să |să-mi )?\w*?(?:" + "|".join(h[0] for h in HYBRIDS) + r"|otpră)\w*", re.I)

# Which of them fit each department, so that "pogasesc" (repay a loan) is not used for everything.
FITS = {
    "CARD": "zabloc razbloc zakaz poter scot poluci",
    "CREDIT": "pogas oform prover pereput scot",
    "TRANSFER": "pereved otprav poluci popoln otmen prover pereput scot",
    "APP": "zavis obnov obnovlenie skaci podkliuc otkliuc zabloc",
    "FRAUD": "zabloc prover otprav pereved otmen scot razobr",
    "ACCOUNT": "oform zapoln vîpisk scot obnov prover",
    "HUMAN": "perezvon razobr prover poluci",
    "NONE": "zakaz perezvon prover otprav poluci razobr",
}


def wants_hybrid(group_id):
    return int(group_id.split("-")[1]) % 2 == 1  # half of every department
ALPHABET = set("abcdefghijklmnopqrstuvwxyzăâîșțабвгдеёжзийклмнопрстуфхцчшщъыьэюя")
CEDILLA = str.maketrans("şţŞŢ", "șțȘȚ")


def load_situations():
    """Return [(group_id, department, situation)]."""
    rows, department, number = [], None, 0
    for line in (DATA / "situations.txt").read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        if line.startswith("["):
            department, number = line.strip("[]"), 0
            continue
        number += 1
        rows.append((f"{department}-{number:03d}", department, line))
    return rows


def style_lines():
    """The labelled lines of the recording file (no TALK, no LONG)."""
    text = RECORDING.read_text(encoding="utf-8")
    return re.findall(r"^- \*\*(?:CARD|CREDIT|TRANSFER|APP|FRAUD|ACCOUNT|HUMAN|NONE)-\d+\*\* (.+)$", text, re.M)


def build_prompt(department, situation, examples, hybrid):
    fitting = random.sample([h for h in HYBRIDS if h[0] in FITS[department].split()], 4)
    near_miss = ""
    if department == "NONE":
        near_miss = "The caller reached the bank but the topic is not this bank's business.\n"
    ending = ""
    if hybrid:
        ending = ("- The mixed form MUST contain at least one Russian word with a Romanian ending, in Latin letters. "
                  "Pick what fits the situation: "
                  + "; ".join(f"{example} ({meaning})" for _, example, meaning in fitting)
                  + ". Change the verb form as the sentence needs. Use it only with its real meaning.\n")
    return f"""You write messages that customers in Moldova say to a bank by phone.
Situation: {situation}. Department: {department}: {DEPARTMENTS[department]}.
{near_miss}Write the SAME message in 3 forms: ro, ru, mixed.
- ro: only Romanian, as spoken in Moldova, with correct diacritics (ă â î ș ț). No Russian words.
- ru: only Russian.
- mixed: Romanian grammar with 1-4 Russian words, as people really talk in Chișinău.
All three say the same thing, with the same facts and the same question.
Rules for mixed:
- It is a Romanian sentence. All pronouns, verbs forms like am/să/mi/te/le and prepositions stay Romanian, in Latin letters.
- Russian is used for whole words or short set phrases only: nouns in their dictionary form (карточка, перевод, счёт), and words like короче, срочно, вообще.
- One word never mixes the two alphabets. A Russian verb with a Romanian ending is written fully in Latin.
{ending}Numbers as words, never digits. No names of people, no card numbers, no bank names. 5-30 words.
Speak like a real person on the phone, not like a letter. Vary the opening; do not always greet.
{"Do not use the words fraud, fraudă or мошенничество." if department == "FRAUD" and "calmly" in situation else ""}
Style examples of the mixed form:
{chr(10).join("- " + e for e in examples)}
Return only JSON with the keys ro, ru, mixed."""


def parse_reply(reply):
    reply = re.sub(r"<think>.*?</think>", "", reply, flags=re.S)
    start, end = reply.find("{"), reply.rfind("}")
    if start < 0 or end < 0:
        raise ValueError("no JSON in reply")
    return json.loads(reply[start:end + 1])


def check_forms(data, group_id):
    """Return the four cleaned forms, or raise ValueError saying what is wrong."""
    forms = {}
    for key in ("ro", "ru", "mixed"):
        text = data.get(key)
        if not isinstance(text, str):
            raise ValueError(f"missing {key}")
        text = " ".join(text.translate(CEDILLA).split())
        # The model garbles "короче" in Latin letters; write it the way a speaker does.
        text = re.sub(r"\b[Cc]oro[pz]e\b", lambda m: "Caroci" if m.group()[0] == "C" else "caroci", text)
        if re.search(r"\d", text):
            raise ValueError(f"digits in {key}")
        if not 3 <= len(text.split()) <= 40:
            raise ValueError(f"bad length in {key}")
        forms[key] = text
    if CYRILLIC.search(forms["ro"]):
        raise ValueError("Cyrillic in ro")
    letters = [c for c in forms["ru"] if c.isalpha()]
    if sum(bool(CYRILLIC.match(c)) for c in letters) < 0.8 * len(letters):
        raise ValueError("ru is not Russian")
    words = re.findall(r"[^\W\d_]+", forms["mixed"])
    cyrillic = sum(bool(CYRILLIC.search(w)) for w in words)
    if wants_hybrid(group_id) and not HYBRID.search(forms["mixed"]):
        raise ValueError("no Russian word with a Romanian ending")
    if not (0 if wants_hybrid(group_id) else 1) <= cyrillic <= 6 or cyrillic >= len(words) / 2:
        raise ValueError("mixed does not have the right share of Russian")
    for word in re.findall(r"\w+(?:-\w+)*", forms["mixed"]):
        if CYRILLIC.search(word) and re.search(r"[a-zăâîșț]", word, re.I):
            raise ValueError("a word mixes two alphabets")
        if word.lower() in {"ми", "мь", "ле", "сэ", "ам", "ла", "пе", "де", "ши"}:
            raise ValueError("a Romanian word is written in Cyrillic")
    if re.search(r"\b(urgently|abroad|the|please)\b", forms["mixed"], re.I):
        raise ValueError("English word in mixed")
    if any(c.isalpha() and c.lower() not in ALPHABET for t in forms.values() for c in t):
        raise ValueError("a letter from another alphabet")
    forms["mixed_nodiacritics"] = to_latin(forms["mixed"], random.Random(group_id))
    return forms


class Client:
    def __init__(self, key):
        self.key = key
        self.lock = threading.Lock()
        self.next_start = 0.0
        self.last_success = time.monotonic()

    def wait_turn(self):
        with self.lock:
            now = time.monotonic()
            start = max(now, self.next_start)
            self.next_start = start + SECONDS_BETWEEN_REQUESTS
        time.sleep(start - now)

    def back_off(self):
        """Make every worker wait, and stop the run if 429 goes on too long."""
        with self.lock:
            if time.monotonic() - self.last_success > GIVE_UP_AFTER:
                raise SystemExit("Only HTTP 429 for 15 minutes. The key may be out of quota; try again later.")
            self.next_start = max(self.next_start, time.monotonic() + PAUSE_AFTER_429)

    def ask(self, prompt):
        body = json.dumps({
            "model": MODEL,
            "messages": [{"role": "user", "content": prompt}],
            "temperature": 0.8,
            "max_tokens": 600,
            "chat_template_kwargs": {"enable_thinking": False},
        }).encode()
        request = urllib.request.Request(URL, data=body, headers={
            "Authorization": f"Bearer {self.key}", "Content-Type": "application/json"})
        while True:
            self.wait_turn()
            try:
                with urllib.request.urlopen(request, timeout=120) as response:
                    content = json.load(response)["choices"][0]["message"]["content"] or ""
                self.last_success = time.monotonic()
                return content
            except urllib.error.HTTPError as e:
                if e.code != 429:
                    raise
                self.back_off()


def generate_one(client, row, examples, seen, lock, out):
    group_id, department, situation = row
    error = None
    for attempt in range(5):
        prompt = build_prompt(department, situation, random.sample(examples, 5), wants_hybrid(group_id))
        try:
            forms = check_forms(parse_reply(client.ask(prompt)), group_id)
        except urllib.error.HTTPError as e:
            if e.code in (401, 403, 404):
                raise SystemExit(f"NVIDIA refused the request (HTTP {e.code}). Check the key and the model name.")
            error = f"HTTP {e.code}"
            time.sleep(10 * (attempt + 1))
            continue
        except (ValueError, KeyError, OSError) as e:
            error = str(e)
            continue
        with lock:
            texts = {t.casefold() for t in forms.values()}
            if texts & seen:
                error = "duplicate"
                continue
            seen.update(texts)
            out.write("".join(json.dumps({"group_id": group_id, "form": f, "department": department,
                                          "text": forms[f]}, ensure_ascii=False) + "\n" for f in FORMS))
            out.flush()
        return None
    return f"{group_id}: {error}"


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--sample", action="store_true", help="only 5 situations, into data/sample.jsonl")
    args = parser.parse_args()
    key = os.environ.get("NVIDIA_API_KEY")
    if not key:
        sys.exit("NVIDIA_API_KEY is not set. See data/README.md.")

    path = DATA / ("sample.jsonl" if args.sample else "messages.jsonl")
    done, seen = set(), set()
    if path.exists():
        lines = path.read_text(encoding="utf-8").splitlines()
        records = []
        for line in lines:
            try:
                records.append(json.loads(line))
            except ValueError:
                pass  # a half-written last line from a stopped run
        counts = {}
        for r in records:
            counts[r["group_id"]] = counts.get(r["group_id"], 0) + 1
        done = {g for g, n in counts.items() if n == len(FORMS)}
        records = [r for r in records if r["group_id"] in done]
        seen = {r["text"].casefold() for r in records}
        temporary = path.with_suffix(".tmp")
        temporary.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in records), encoding="utf-8")
        temporary.replace(path)

    rows = load_situations()
    if args.sample:
        rows = [r for r in rows if r[0] in SAMPLE]
    todo = [r for r in rows if r[0] not in done]
    print(f"{len(done)} situations done, {len(todo)} to go", flush=True)

    client, lock, examples, failed = Client(key), threading.Lock(), style_lines(), []
    with path.open("a", encoding="utf-8") as out, ThreadPoolExecutor(max_workers=3) as pool:
        jobs = [pool.submit(generate_one, client, r, examples, seen, lock, out) for r in todo]
        try:
            for i, job in enumerate(as_completed(jobs), 1):
                problem = job.result()
                if problem:
                    failed.append(problem)
                if i % 20 == 0 or i == len(todo):
                    print(f"{i}/{len(todo)}, failed {len(failed)}", flush=True)
        except BaseException:
            for job in jobs:
                job.cancel()
            raise
    for problem in failed:
        print("failed", problem)
    if failed:
        print("Run the same command again to retry the failed ones.")


if __name__ == "__main__":
    main()
