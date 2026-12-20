"""Text cleanup shared by training and the live demo. Standard library only.

    from cleanup.normalize import normalize
"""
import csv
import re
import unicodedata
from pathlib import Path

_CEDILLA = str.maketrans("şţŞŢ", "șțȘȚ")
# A whole word, hyphens included: "pin-kod" is one word, and so is "mi-a".
_WORD = re.compile(r"\w+(?:-\w+)*")


def _load_words():
    with open(Path(__file__).with_name("words.csv"), encoding="utf-8-sig", newline="") as f:
        return {unicodedata.normalize("NFC", row["latin"].strip().lower()).translate(_CEDILLA):
                row["cyrillic"].strip() for row in csv.DictReader(f)}


_WORDS = _load_words()


def _replace(match):
    word = match.group()
    cyrillic = _WORDS.get(word.lower())
    if cyrillic is None:
        return word
    if len(word) > 1 and word.isupper():
        return cyrillic.upper()
    if word[0].isupper():
        return cyrillic[0].upper() + cyrillic[1:]
    return cyrillic


def normalize(text: str) -> str:
    """NFC, comma-below ș ț, single spaces, known Russian words in Latin letters -> Cyrillic."""
    text = unicodedata.normalize("NFC", text).translate(_CEDILLA)
    text = " ".join(text.split())
    return _WORD.sub(_replace, text)
