"""Make one readable transcript out of two, offline and without another model.

FraPiz writes good Romanian but spells Russian words by ear in Latin letters. Parakeet often has
the same word in Cyrillic. polish() keeps the FraPiz text and replaces a word only if it is not a
known Romanian word AND Parakeet wrote a known, similar-sounding Russian word at the same moment.

Guessing from the sound alone was tried and dropped: it damaged pure Romanian speech
(24.6% -> 26.8% wrong words on the ROMPAR clips).

vocab_ro.txt and vocab_ru.txt: words from data/messages.jsonl and from servicii.gov.md descriptions.
"""
import re
from collections import Counter
from functools import lru_cache
from pathlib import Path

import numpy as np

from speech.score import clean

MAX_DIFFERENCE = 0.50  # share of sounds that may differ between the two versions of a word
TO_LATIN = str.maketrans({
    **dict(zip("абвгдезийклмнопрстуфыэ", "abvgdeziiclmnoprstufie")), "ё": "io", "ж": "j", "х": "h", "ц": "t", "ч": "c",
    "ш": "s", "щ": "s", "ъ": "", "ь": "", "ю": "iu", "я": "ia", "ă": "a", "î": "i", "ș": "s", "ț": "t", "k": "c", "y": "i"})


def read_vocabulary(name):
    return frozenset(Path(__file__).with_name(name).read_text(encoding="utf-8").split())


RUSSIAN, ROMANIAN = read_vocabulary("vocab_ru.txt"), read_vocabulary("vocab_ro.txt")


@lru_cache(maxsize=None)
def spoken(word):
    """Rough pronunciation: unstressed o/a and e/i sound alike, double letters count once."""
    s = clean(word).translate(TO_LATIN).replace("o", "a").replace("e", "i").replace("gh", "g").replace("ci", "c")
    return re.sub(r"(.)\1", r"\1", s)


def distance(a, b):
    row = list(range(len(b) + 1))
    for i, x in enumerate(a, 1):
        before, row[0] = row[0], i
        for j, y in enumerate(b, 1):
            before, row[j] = row[j], min(row[j] + 1, row[j - 1] + 1, before + (x != y))
    return row[-1]


def difference(a, b):
    a, b = spoken(a), spoken(b)
    return distance(a, b) / max(len(a), len(b), 1)


def is_cyrillic(word):
    return bool(re.fullmatch("[а-яё]+", word))


def match_positions(first, second):
    """For every word of `second`, the words of `first` (indexes) that were said at the same moment."""
    a, b = [[clean(w).translate(TO_LATIN) for w in ws] for ws in (first, second)]
    sa, sb = "".join(a), "".join(b)
    d = np.zeros((len(sa) + 1, len(sb) + 1), int)
    d[:, 0], d[0] = range(len(sa) + 1), range(len(sb) + 1)
    for i in range(1, len(sa) + 1):
        for j in range(1, len(sb) + 1):
            d[i, j] = min(d[i - 1, j] + 1, d[i, j - 1] + 1, d[i - 1, j - 1] + (sa[i - 1] != sb[j - 1]))
    in_a = [k for k, w in enumerate(a) for _ in w]
    in_b = [k for k, w in enumerate(b) for _ in w]
    hits, i, j = [Counter() for _ in b], len(sa), len(sb)
    while i and j:
        if d[i, j] == d[i - 1, j - 1] + (sa[i - 1] != sb[j - 1]):
            hits[in_b[j - 1]][in_a[i - 1]] += 1
            i, j = i - 1, j - 1
        elif d[i, j] == d[i - 1, j] + 1:
            i -= 1
        else:
            j -= 1
    return [sorted(k for k, n in h.items() if n >= len(a[k]) / 2) for h in hits]


def polish(text: str, also: str = "", trusted: bool = False) -> str:
    """trusted: `also` comes from our trained Whisper, which knows Russian words well. Then its word
    wins even if FraPiz wrote real Romanian words there ("raza" for "раза")."""
    pieces = re.findall(r"\w+(?:-\w+)*|[^\w\s]", text)
    at = [k for k, p in enumerate(pieces) if re.match(r"\w", p)]
    words, other = [pieces[k] for k in at], re.findall(r"\w+", also)
    new, done = list(words), set()
    if words and other:
        for word, span in zip(other, match_positions(words, other)):
            word = word.lower()
            if not span or done & set(span) or not is_cyrillic(word) or word not in RUSSIAN:
                continue
            strange = trusted or any(clean(words[k]) not in ROMANIAN for k in span)
            if strange and difference("".join(words[k] for k in span), word) <= MAX_DIFFERENCE:
                new[span[0]] = word
                for k in span[1:]:
                    new[k] = ""
                done |= set(span)
    for k, word in zip(at, new):
        pieces[k] = word
    line = re.sub(r"\s+([,.?!;:])", r"\1", " ".join(p for p in pieces if p))
    return line[:1].upper() + line[1:]


def combine(frapiz: str, whisper: str, parakeet: str) -> str:
    """Best readable text from three models: trained Whisper alone for plain Romanian, else a merge."""
    if not re.search("[а-яё]", whisper, re.I):
        return whisper or frapiz or parakeet
    return polish(polish(frapiz, whisper, trusted=True), parakeet) if frapiz else whisper
