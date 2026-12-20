"""Training examples for the Jev-style model: (question, options, message, probability of every option).

    .venv/bin/python -W ignore -m router.teach.system_one_data      # collect Haiku's files into data/questions.jsonl, print a few examples

Three sources:
  data/teacher.jsonl     3,063 bank messages judged by Qwen3.6-27B. Every time they are shown, the options are shuffled, renamed,
                         joined or removed, so the model has to read them
  data/questions.jsonl   invented messages for other places, with their own questions, options and answers, by Claude Haiku
  public training sets   BANKING77 (English) and MASSIVE (Romanian), with a different choice of options every time
"""
import csv
import json
import random
import re

import numpy as np

from router.common import DEPARTMENTS, ROOT

LABELS = sorted(DEPARTMENTS)
FILE, RAW = ROOT / "data/questions.jsonl", ROOT / "out/typed"
RULES = ("Rules for unclear cases: a blocked card is CARD. A certificate about a loan is CREDIT. A late salary is TRANSFER. A blocked app login is APP. "
         "A statement for an embassy is ACCOUNT. FRAUD wins over every other department.")
BANK = ("You route messages for a bank in Moldova. Customers write in Romanian, Russian, or a mix of both, often in chat spelling. "
        "Which department should get this message? " + RULES)
BANK_SHORT = ["Which department should get this message?", "Which department of the bank should handle this?", "Route this message.", "Who should answer the customer?",
              "Ce departament trebuie să răspundă?", "Какой отдел банка должен ответить?", "What is the message about?"]
NAMES = {
    "CARD": ["cards", "card_service", "bank card", "Carduri", "Карты"], "CREDIT": ["loans", "credit_team", "Credite", "Кредиты", "lending"],
    "TRANSFER": ["transfers", "payments", "Transferuri și plăți", "Переводы", "money_transfer"], "APP": ["mobile_app", "app support", "Aplicația", "Приложение", "internet_banking"],
    "FRAUD": ["fraud", "security", "scam_or_theft", "Fraudă", "Мошенничество"], "ACCOUNT": ["accounts", "account_service", "Conturi", "Счета и справки", "accounts and statements"],
    "HUMAN": ["operator", "complaints", "talk_to_a_person", "Operator", "Оператор или жалоба"], "NONE": ["other", "not_a_bank_question", "Altceva", "Не про банк", "unrelated"]}
ABOUT = {
    "CARD": ["Is this about a bank card or its PIN?", "Este vorba despre un card?"], "CREDIT": ["Is the message about a loan?", "Речь о кредите?"],
    "TRANSFER": ["Is this about money the customer sent or is waiting for?", "Este vorba despre un transfer?"], "APP": ["Is the problem in the mobile app or internet banking?", "Проблема в приложении?"],
    "FRAUD": ["Could this be a scam or theft?", "Is the customer possibly a victim of fraud?", "Poate fi o înșelătorie?", "Это похоже на мошенничество?"],
    "ACCOUNT": ["Is this about an account, a statement or a deposit?"], "HUMAN": ["Does the customer want to talk to a person or complain?", "Клиент хочет поговорить с человеком?"],
    "NONE": ["Is the message unrelated to the bank?", "Is this message not meant for a bank?"]}
JOINED = [
    {"MONEY": ["TRANSFER", "ACCOUNT", "CREDIT"], "TECHNICAL": ["APP", "CARD"], "SECURITY": ["FRAUD"], "OTHER": ["HUMAN", "NONE"]},
    {"sales": ["CREDIT"], "support": ["APP", "CARD", "ACCOUNT", "TRANSFER"], "security": ["FRAUD"], "person": ["HUMAN"], "not_ours": ["NONE"]},
    {"urgent_security": ["FRAUD"], "everyday_banking": ["CARD", "APP", "TRANSFER", "ACCOUNT", "CREDIT"], "complaints_and_other": ["HUMAN", "NONE"]}]
ASK = [("noul", "Is the customer angry or upset?"), ("score", "How soon does this need an answer?", ["no hurry", "this week", "today", "right now"]),
       ("noul", "Has the customer lost money, or is about to?"), ("noul", "Does the customer only ask for information, not for an action?"),
       ("noul", "Has the customer already tried to solve it before?"), ("score", "How clear is the request?", ["unclear", "partly clear", "clear"])]
PUBLIC = {"banking77": ["You classify questions from customers of an online bank. Which category fits this message?", "What does the customer need?", "Which category fits this message?"],
          "massive": ["You classify requests that people say in Romanian to a voice assistant. Which category fits this message?", "What should the assistant do?", "Which category fits this message?"]}


NOTHING = ["none of these", "other", "OTHER", "something else", "none_of_the_above", "Altceva", "nimic din acestea", "другое", "ничего из этого"]
OTHER = {"other", "altele", "altceva", "другое", "none", "other_request", "something else"}


def level(i, n):
    """A scale answer is never exactly one level: its neighbours get a little."""
    p = np.array([{0: 1.0, 1: .12}.get(abs(i - j), .01) for j in range(n)])
    return (p / p.sum()).tolist()


def read_haiku():
    """Haiku's files -> rows of data/questions.jsonl. Lines that do not follow the format are counted and dropped."""
    rows, bad = [], 0
    for f in sorted((RAW / "haiku").glob("*.txt")):
        place, questions = None, []
        for line in f.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if line.startswith("## "):
                place, questions = line[3:].strip().lower(), []
            elif re.match(r"(CHOICE|YESNO|SCALE)\s*\|", line):
                part = [x.strip() for x in line.split("|")]
                options = [[y.strip() for y in x.split(" = ", 1)] for x in part[2].split(";") if x.strip()] if len(part) > 2 else [["yes"], ["no"]]
                questions.append({"type": {"CHOICE": "choice", "YESNO": "noul", "SCALE": "score"}[part[0]], "instructions": part[1], "options": [[o[0], o[1] if len(o) > 1 else None] for o in options]})
            elif line.startswith("- ") and questions:
                part = [x.strip() for x in line[2:].split("||")]
                try:
                    assert len(part) == len(questions) + 1 and len(part[0]) > 4
                    answers = []
                    for q, a in zip(questions, part[1:]):
                        names = [o[0] for o in q["options"]]
                        if q["type"] == "choice":
                            p = np.zeros(len(names))
                            for name, share in re.findall(r"([^,]+?)\s+(\d+)\s*%?(?:,|$)", a):
                                p[names.index(name.strip())] += int(share)
                            assert p.sum() >= 50
                            p = (p / p.sum() * .97 + .03 / len(p)).tolist()
                        elif q["type"] == "noul":
                            yes = min(max(int(a.rstrip("%")) / 100, .02), .98)
                            p = [yes, 1 - yes]
                        else:
                            p = level([n.lower() for n in names].index(a.lower()), len(names))
                        answers.append([round(float(x), 4) for x in p])
                    rows.append({"place": place, "text": part[0], "questions": questions, "answers": answers})
                except (AssertionError, ValueError):
                    bad += 1
    return rows, bad


def read_ask():
    """Haiku's answers to six fixed questions about 700 of our bank messages."""
    if not (RAW / "ask/texts.json").exists():
        return []
    texts, rows = json.load(open(RAW / "ask/texts.json", encoding="utf-8")), []
    for f in sorted((RAW / "ask").glob("out*.txt")):
        for line in f.read_text(encoding="utf-8").splitlines():
            x = line.split()
            if len(x) == 7 and all(v.isdigit() for v in x) and int(x[0]) < len(texts):
                answers = []
                for (kind, *rest), v in zip(ASK, map(int, x[1:])):
                    if kind == "noul":
                        yes = min(max(v / 100, .02), .98)
                        answers.append([round(yes, 4), round(1 - yes, 4)])
                    else:
                        answers.append([round(v_, 4) for v_ in level(min(max(v, 1), len(rest[1])) - 1, len(rest[1]))])
                rows.append({"place": "bank", "text": texts[int(x[0])], "answers": answers,
                             "questions": [{"type": k, "instructions": r[0], "options": [[o, None] for o in (r[1] if k == "score" else ["yes", "no"])]} for k, *r in ASK]})
    return rows


class Examples:
    """Draws training examples. part: "train", or "check" for places and bank messages that are never trained on."""

    def __init__(self, seed=1, public=True):
        from router.teach.train import training_rows

        rng = random.Random(seed)
        bank = training_rows()
        keys = sorted({r["key"] for r in bank})
        rng.shuffle(keys)
        held = set(keys[:len(keys) // 10])
        asked = [json.loads(x) for x in FILE.read_text(encoding="utf-8").splitlines()]
        places = sorted({r["place"] for r in asked} - {"bank"})
        rng.shuffle(places)
        self.held_places = places[:max(4, len(places) // 8)]
        held_texts = {r["text"] for r in bank if r["key"] in held}
        self.bank = {"train": [r for r in bank if r["key"] not in held], "check": [r for r in bank if r["key"] in held]}
        self.asked = {"train": [r for r in asked if r["place"] not in self.held_places and r["text"] not in held_texts],
                      "check": [r for r in asked if r["place"] in self.held_places or r["text"] in held_texts]}
        target = np.array([[r["p"][d] for d in LABELS] for r in self.bank["train"]])
        chance = (target * np.clip(target.sum(0).mean() / target.sum(0), .3, 3)).sum(1)
        self.chance = np.cumsum(chance / chance.sum())
        self.public = {}
        if public:
            with open(ROOT / "out/bench/bank77_train.csv", encoding="utf-8") as f:
                self.public["banking77"] = [(r["text"].strip(), r["category"]) for r in csv.DictReader(f)]
            with open(ROOT / "out/bench/ro-RO.jsonl", encoding="utf-8") as f:
                self.public["massive"] = [(x["utt"], x["intent"]) for x in map(json.loads, f) if x["partition"] == "train"]
        self.public_labels = {k: sorted({y for _, y in v}) for k, v in self.public.items()}

    def bank_row(self, rng):
        return self.bank["train"][min(int(np.searchsorted(self.chance, rng.random())), len(self.bank["train"]) - 1)]

    def bank_route(self, r, rng):
        """The 8 departments, usually as in the product, sometimes with other names and order."""
        order = LABELS[:] if rng.random() < .2 else rng.sample(LABELS, 8)
        if rng.random() < .65:
            return BANK if rng.random() < .7 else rng.choice(BANK_SHORT), [(d, DEPARTMENTS[d]) for d in order], r["text"], [r["p"][d] for d in order]
        style, told = rng.randrange(5), rng.random() < .6
        return rng.choice(BANK_SHORT), [(NAMES[d][style], DEPARTMENTS[d] if told else None) for d in order], r["text"], [r["p"][d] for d in order]

    def bank_other(self, r, rng):
        """Other questions whose answer follows from the same judgement."""
        x, p = rng.random(), r["p"]
        if x < .4:  # yes or no
            best = max(p, key=p.get)
            d = best if rng.random() < .45 else "FRAUD" if rng.random() < .3 else rng.choice(LABELS)
            told = [(None, None), ("it is", "it is not")][rng.random() < .15]
            return rng.choice(ABOUT[d]), [("yes", told[0]), ("no", told[1])], r["text"], [p[d], 1 - p[d]]
        if x < .65:  # departments joined into larger teams
            teams = rng.choice(JOINED)
            names = rng.sample(list(teams), len(teams))
            return rng.choice(BANK_SHORT[:5]), [(n, "; ".join(DEPARTMENTS[d] for d in teams[n])) for n in names], r["text"], [sum(p[d] for d in teams[n]) for n in names]
        keep = rng.sample([d for d in LABELS if d != "NONE"], rng.randint(2, 5))  # some departments, the rest is "other"
        style, told = rng.randrange(-3, 5), rng.random() < .7
        options = [(d if style < 0 else NAMES[d][style], DEPARTMENTS[d] if told else None) for d in keep]
        other = rng.choice(["OTHER", "other", "none_of_these", "Altceva", "другое"])
        return rng.choice(BANK_SHORT), options + [(other, rng.choice([None, "none of these", "everything else"]))], r["text"], [p[d] for d in keep] + [1 - sum(p[d] for d in keep)]

    def asked_one(self, r, rng, k=None, plain=False):
        k = rng.choices(range(len(r["questions"])), [2 if q["type"] == "choice" else 1 for q in r["questions"]])[0] if k is None else k
        q, p = r["questions"][k], r["answers"][k]
        pairs = list(zip([tuple(o) for o in q["options"]], p))
        if q["type"] == "choice" and not plain:
            rng.shuffle(pairs)
            if len(pairs) > 4 and rng.random() < .4:  # leave out options that are clearly wrong
                pairs = [x for x in pairs if x[1] > .1 or rng.random() < .6]
            if rng.random() < .2 and sum(len(o[0]) > 3 for o, _ in pairs) == len(pairs):
                pairs = [((o[0], None), x) for o, x in pairs]
            if rng.random() < .25:
                change = rng.choice([str.lower, str.upper, lambda s: s.replace("_", " ").capitalize()])
                pairs = [((change(o[0]), o[1]), x) for o, x in pairs]
            best = max(pairs, key=lambda x: x[1])
            if best[1] > .85 and len(pairs) > 3 and rng.random() < .15:  # the right option is missing
                pairs.remove(best)
                pairs = [x for x in pairs if x[0][0].lower() not in OTHER] + [((rng.choice(NOTHING), None), best[1])]
        if len(pairs) < 2:
            pairs = list(zip([tuple(o) for o in q["options"]], p))
        total = sum(x for _, x in pairs)
        return q["instructions"], [o for o, _ in pairs], r["text"], [x / total for _, x in pairs]

    def public_one(self, rng):
        name = rng.choice(list(self.public))
        text, label = rng.choice(self.public[name])
        labels = self.public_labels[name]
        if rng.random() < .12:
            asked = label if rng.random() < .5 else rng.choice(labels)
            yes = .97 if asked == label else .03
            return f"Is this message about: {asked.replace('_', ' ')}?", [("yes", None), ("no", None)], text, [yes, 1 - yes]
        n = len(labels) if rng.random() < .05 else rng.randint(3, 24)
        words = set(label.split("_"))
        near = [x for x in labels if x != label and words & set(x.split("_"))]
        others = rng.sample(near, min(len(near), n // 2))
        others += rng.sample([x for x in labels if x != label and x not in others], max(0, n - 1 - len(others)))
        missing = rng.random() < .25  # the right option is not in the list: the answer is "none of these"
        right = rng.choice(NOTHING) if missing else label
        options = others + [right] + ([rng.choice(NOTHING)] if not missing and rng.random() < .25 else [])
        rng.shuffle(options)
        p = [.97 if x == right else .03 / (len(options) - 1) for x in options]
        return rng.choice(PUBLIC[name]), [(x, None) for x in options], text, p

    def draw(self, rng):
        """(question, options, message, probabilities, is the spelling ours to change, is it a scale)"""
        x = rng.random()
        if x < .30:
            r = self.bank_row(rng)
            return *self.bank_route(r, rng), r["source"] != "banking77", False
        if x < .47:
            r = self.bank_row(rng)
            return *self.bank_other(r, rng), r["source"] != "banking77", False
        if x < .82 or not self.public:
            r = rng.choice(self.asked["train"])
            k = rng.choices(range(len(r["questions"])), [2 if q["type"] == "choice" else 1 for q in r["questions"]])[0]
            return *self.asked_one(r, rng, k), rng.random() < .4, r["questions"][k]["type"] == "score"
        return *self.public_one(rng), False, False


def main():
    from router.common import embed, load_recording_texts
    from router.train import NEAR_COPY

    rows, bad = read_haiku()
    asked = read_ask()
    town = [line.strip().split("|")[1] for line in open(ROOT / "benchmark/town_hall.txt", encoding="utf-8")]
    tests = embed(town + [t for *_, t in load_recording_texts()])
    near = (embed([r["text"] for r in rows]) @ tests.T).max(1) >= NEAR_COPY if rows else []
    kept = [r for r, n in zip(rows, near) if not n]
    with open(FILE, "w", encoding="utf-8") as f:
        f.writelines(json.dumps(r, ensure_ascii=False) + "\n" for r in kept + asked)
    print(f"{len(rows)} messages for {len({r['place'] for r in rows})} places, {bad} lines dropped for a wrong format, {sum(near)} too close to a test message; "
          f"{len(asked)} bank messages with extra questions; {sum(len(r['questions']) for r in kept + asked)} answered questions")
    e, rng = Examples(), random.Random(0)
    print("never trained on:", e.held_places)
    for _ in range(6):
        q, o, t, p, *_ = e.draw(rng)
        print(f"\n{q[:110]}\n  {t[:140]}\n  " + " | ".join(f"{n} {x:.2f}" for (n, _), x in list(zip(o, p))[:9]))


if __name__ == "__main__":
    main()
