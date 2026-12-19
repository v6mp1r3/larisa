"""Shared pieces of the router: departments, embedding model, text cleanup, data loading."""
import hashlib
import os
import re
from functools import lru_cache
from pathlib import Path

os.environ.setdefault("HF_HUB_OFFLINE", "1")  # never go online; BGE-M3 must already be cached
os.environ.setdefault("HF_HUB_DISABLE_IMPLICIT_TOKEN", "1")

ROOT = Path(__file__).resolve().parent.parent
MODEL_FILE = ROOT / "router" / "baseline.joblib"
RECORDING_FILE = ROOT / "docs" / "recording" / "moldovan-texts-to-read.md"

DEPARTMENTS = {
    "CARD": "Lost, blocked, swallowed, damaged or new bank card, PIN code",
    "CREDIT": "Loans, instalments, interest, mortgage, early repayment",
    "TRANSFER": "Money transfers and payments the customer made that are late, wrong or missing",
    "APP": "Mobile app or internet banking: login, password, SMS code, errors",
    "FRAUD": "Scam calls, shared codes, payments the customer did not make",
    "ACCOUNT": "Opening or closing accounts, statements, certificates, deposits, personal data",
    "HUMAN": "The customer wants to talk to a person or make a complaint",
    "NONE": "Nothing to do with the bank",
}

try:
    from cleanup.normalize import normalize
except ModuleNotFoundError as e:
    if e.name not in ("cleanup", "cleanup.normalize"):
        raise

    def normalize(text: str) -> str:
        """Stub until plan 3 delivers cleanup/normalize.py."""
        return text


def cleanup_version() -> str:
    """Fingerprint of the cleanup code and word list: training and live use must match."""
    files = [p for p in (ROOT / "cleanup" / "normalize.py", ROOT / "cleanup" / "words.csv") if p.exists()]
    return hashlib.sha256(b"".join(p.read_bytes() for p in files)).hexdigest()[:12] if files else "none"


@lru_cache(maxsize=1)
def embedder():
    import torch
    from sentence_transformers import SentenceTransformer

    return SentenceTransformer("BAAI/bge-m3", local_files_only=True, device="mps" if torch.backends.mps.is_available() else "cpu")


def embed(texts):
    return embedder().encode([normalize(t) for t in texts], normalize_embeddings=True, show_progress_bar=False)


def embed_pairs(first, second):
    """One vector per recording from two transcripts of it (two speech models heard the same audio)."""
    import numpy as np

    v = embed(first) + embed(second)
    return v / np.linalg.norm(v, axis=1, keepdims=True)


def load_recording_texts():
    """(code, department, text) for every labelled line. TALK lines are not bank requests."""
    md = RECORDING_FILE.read_text(encoding="utf-8")
    rows = [(f"{d}-{n}", d, t) for d, n, t in re.findall(r"^- \*\*([A-Z]+)-(\d+)\*\* (.+)$", md, re.M)]
    rows += [(f"LONG-{n}", d, t) for n, d, t in re.findall(r"^\*\*LONG-(\d+)\*\* \(([A-Z]+)\)\n(.+)$", md, re.M)]
    return [r for r in rows if r[1] in DEPARTMENTS]
