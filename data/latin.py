"""Rewrite a mixed message entirely in Latin letters without diacritics, as typed in a chat.

Spellings are picked at random, so one Russian word appears in several forms.
"""
import csv
import re
from pathlib import Path

PLAIN = str.maketrans("ăâîșțĂÂÎȘȚ", "aaistAAIST")
CYRILLIC_WORD = re.compile(r"[а-яёА-ЯЁ]+(?:-[а-яёА-ЯЁ]+)*")

LETTERS = {
    "а": ["a"], "б": ["b"], "в": ["v"], "г": ["g"], "д": ["d"], "е": ["e"], "ё": ["io", "e"],
    "ж": ["j", "j", "zh"], "з": ["z"], "и": ["i"], "й": ["i", "i", "y"], "к": ["k", "k", "c"],
    "л": ["l"], "м": ["m"], "н": ["n"], "о": ["o"], "п": ["p"], "р": ["r"], "с": ["s"], "т": ["t"],
    "у": ["u"], "ф": ["f"], "х": ["h", "h", "kh"], "ц": ["t", "ts"], "ч": ["ci", "ch"],
    "ш": ["sh", "sh", "s"], "щ": ["sh", "sci"], "ъ": [""], "ы": ["i", "y"], "ь": [""],
    "э": ["e"], "ю": ["iu", "iu", "yu"], "я": ["ia", "ea", "ya"], "-": ["-"],
}


def _known_spellings():
    spellings = {}
    path = Path(__file__).resolve().parent.parent / "cleanup/words.csv"
    with path.open(encoding="utf-8", newline="") as f:
        for row in csv.DictReader(f):
            spellings.setdefault(row["cyrillic"], []).append(row["latin"].translate(PLAIN))
    return spellings


KNOWN = _known_spellings()


def _by_letter(word, rng):
    out, i = "", 0
    while i < len(word):
        letter, following = word[i], word[i + 1] if i + 1 < len(word) else ""
        if letter == "ч" and following and following in "аеио":
            vowel = {"а": "a", "е": "e", "и": "i", "о": "o"}[following]
            soft = {"a": "cea", "e": "ce", "i": "ci", "o": "cio"}[vowel]
            out += rng.choice([soft, "ch" + vowel])
            i += 2
            continue
        # "к" may be written "c" only where Romanian would read it the same way.
        choices = LETTERS[letter]
        if letter == "к" and following in "еиыэюяь":
            choices = ["k"]
        out += rng.choice(choices)
        i += 1
    return out


def to_latin(text, rng):
    def replace(match):
        word = match.group()
        lower = word.lower()
        known = KNOWN.get(lower)
        return rng.choice(known) if known and rng.random() < 0.7 else _by_letter(lower, rng)

    text = CYRILLIC_WORD.sub(replace, text).translate(PLAIN).lower()
    return text.rstrip(" .!")
