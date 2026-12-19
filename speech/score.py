"""Word error rate with the same cleanup on both sides."""
import re
import unicodedata

import jiwer

_MAP = str.maketrans("şţâ", "șțî")  # old letters, and î/â spelling differences


def clean(text):
    text = unicodedata.normalize("NFC", text).lower().translate(_MAP)
    return " ".join(re.sub(r"[^\w\s]|_", " ", text).split())


def errors(reference, hypothesis):
    """(word errors, reference words, character errors, reference characters)"""
    r, h = clean(reference), clean(hypothesis)
    w = jiwer.process_words(r, h)
    c = jiwer.process_characters(r, h)
    return (w.substitutions + w.deletions + w.insertions, len(r.split()),
            c.substitutions + c.deletions + c.insertions, len(r))


def rompar_errors(reference, hypothesis):
    """ROMPAR marks cut-off endings as servi[ciului]. Both "servi" and "serviciului" are accepted."""
    audible = re.sub(r"\[[^\]]*\]", "", reference)
    full = reference.replace("[", "").replace("]", "")
    options = [errors(x, hypothesis) for x in (audible, full) if clean(x)]
    return min(options, key=lambda e: (e[0] / e[1], e[2] / e[3]))
