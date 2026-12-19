"""Check data/messages.jsonl and write 100 random lines to data/review.txt.

    python3 data/check.py [file.jsonl]
"""
import json
import random
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

from generate import DATA, DEPARTMENTS, FORMS

BANKS = ["maib", "moldindconbank", "micb", "victoriabank", "moldova-agroindbank", "fincombank",
         "otp", "eximbank", "энергбанк", "виктория", "маиб", "молдиндконбанк"]
# Capitalised words that are fine in the middle of a sentence.
ALLOWED_CAPITALS = set("""Bună Italia Germania Turcia Chișinău Chisinau Rusia Moldova Orhei Bălți Balti
România Romania Franța Franta IBAN SMS PIN QR SIM TV SEPA IDNP Google Internet Banking English
Италия Германия Турция Кишинёв Кишинев Россия Молдова Оргеев Бельцы Румыния Франция Я Вы Вам Вас Ваш
Здравствуйте Алло Europa""".split())


def names_in(text):
    """Capitalised words that do not start a sentence: possible names of people or companies."""
    found = []
    for sentence in re.split(r"[.!?…:]+", text):
        words = re.findall(r"[^\W\d_]+", sentence)
        found += [w for w in words[1:] if w[0].isupper() and w not in ALLOWED_CAPITALS]
    return found


def main():
    path = Path(sys.argv[1]) if len(sys.argv) > 1 else DATA / "messages.jsonl"
    records, problems = [], []
    for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        try:
            r = json.loads(line)
            assert set(r) == {"group_id", "form", "department", "text"}
            assert r["department"] in DEPARTMENTS and r["form"] in FORMS and r["text"].strip()
            assert r["group_id"].startswith(r["department"] + "-")
            records.append(r)
        except (ValueError, AssertionError, KeyError, AttributeError):
            problems.append(f"line {number}: invalid")

    groups = defaultdict(list)
    for r in records:
        groups[r["group_id"]].append(r["form"])
    problems += [f"{g}: forms {f}" for g, f in groups.items() if sorted(f) != sorted(FORMS)]

    for text, n in Counter(r["text"].casefold() for r in records).items():
        if n > 1:
            problems.append(f"duplicate x{n}: {text}")

    for r in records:
        where = f"{r['group_id']} {r['form']}"
        if re.search(r"\d", r["text"]):
            problems.append(f"{where}: digits: {r['text']}")
        if any(re.search(rf"\b{b}\b", r["text"], re.I) for b in BANKS):
            problems.append(f"{where}: bank name: {r['text']}")
        if names_in(r["text"]):
            problems.append(f"{where}: possible name {names_in(r['text'])}: {r['text']}")

    print(f"{len(records)} messages, {len(groups)} situations")
    for department, n in Counter(d.split("-")[0] for d in groups).items():
        print(f"  {department}: {n}")
    print(f"{len(problems)} problems")
    print("\n".join(problems[:100]))

    random.seed(1)
    chosen = random.sample(records, min(100, len(records)))
    (DATA / "review.txt").write_text(
        "".join(f"{r['group_id']:14}{r['form']:20}{r['text']}\n" for r in chosen), encoding="utf-8")
    print(f"{len(chosen)} random lines in {DATA / 'review.txt'}")


if __name__ == "__main__":
    main()
