"""Lightweight 100% local knowledge retriever over backend/knowledge/*.md|*.txt.

Chunks official BNM / FGDSB / Legis.md extracts, indexes them with BM25-style
scoring + Moldovan RO/RU colloquial query expansion, and returns a concise
2-4 sentence answer in everyday Romanian with a short source citation.
"""

from __future__ import annotations

import math
import re
import unicodedata
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable

KNOWLEDGE_DIR = Path(__file__).resolve().parent / "knowledge"

_STOPWORDS = frozenset(
    {
        "a", "ai", "al", "ale", "am", "ar", "are", "as", "au", "avem", "aveti",
        "ca", "cam", "cand", "care", "cat", "cate", "cati", "ce", "cel", "cea",
        "cei", "cele", "cu", "cum", "da", "daca", "dar", "de", "deci", "despre",
        "din", "doar", "e", "el", "ea", "ei", "ele", "este", "eu", "fac", "face",
        "fara", "fi", "fie", "fost", "iar", "il", "imi", "in", "intre", "iti",
        "la", "le", "li", "lor", "lui", "ma", "mai", "me", "meu", "mi", "ne",
        "ni", "nu", "o", "ori", "pe", "pentru", "peste", "pot", "poate", "prin",
        "sa", "sai", "sau", "se", "si", "sint", "sunt", "ta", "te", "ti", "tot",
        "tu", "un", "una", "unde", "unei", "unui", "va", "ve", "vi", "voi", "vreau",
    }
)

# Maps Moldovan colloquialisms & Russian loanwords (ASCII-folded) to regulatory terms
_QUERY_EXPANSIONS: tuple[tuple[re.Pattern[str], tuple[str, ...]], ...] = (
    (
        re.compile(r"\b(spravc\w*|справк\w*|adeverint\w*|fara\s+salari\w*|fara\s+venit\w*)\b", re.I),
        ("imposibilitatii", "demonstrarii", "venitului", "confirmat", "salariului", "minim", "rsdv", "40", "bonitate"),
    ),
    (
        re.compile(r"\b(credit\w*|кредит\w*|imprumut\w*|ipotec\w*|rata|rate|indatorar\w*|rsdv|rcg|responsabil\w*|leasing|60/2026)\b", re.I),
        ("creditare", "responsabila", "rsdv", "rcg", "40", "80", "scadenta", "bonitate", "60", "2026"),
    ),
    (
        re.compile(r"\b(mia|instant|me2me|numar\s+de\s+telefon)\b", re.I),
        ("mia", "plati", "instant", "comision", "10", "000", "5", "25", "secunde", "limita"),
    ),
    (
        re.compile(r"\b(transfer\w*|perevod\w*|перевод\w*|plat\w*|плат\w*|swift|international\w*)\b", re.I),
        ("mia", "transfer", "plati", "comision", "internationale", "servicii", "plata"),
    ),
    (
        re.compile(r"\b(depozit\w*|депозит\w*|fgdsb|garant\w*|deponent\w*|faliment|economi\w*|160/2023)\b", re.I),
        ("fgdsb", "acoperire", "200", "000", "lei", "garantate", "7", "zile", "compensare"),
    ),
    (
        re.compile(r"\b(nalic\w*|nalisc\w*|наличк\w*|numerar|bancomat\w*|atm|scot\w*|retrag\w*)\b", re.I),
        ("bancomat", "bancomatele", "numerar", "retragere", "comision", "suma", "verificati"),
    ),
    (
        re.compile(r"\b(card\w*|карт\w*|cartoc\w*|pierd\w*|bloc\w*|furat)\b", re.I),
        ("card", "pierdere", "furt", "blocarea", "blocare", "banca", "24", "suport"),
    ),
    (
        re.compile(r"\b(procent\w*|процент\w*|comision\w*|doband\w*)\b", re.I),
        ("comision", "comisioane", "dobanda", "tarif"),
    ),
    (
        re.compile(r"\b(fraud\w*|scam|escroc\w*|мошен\w*|inselaciun\w*|sms|cod\w*|link|phishing)\b", re.I),
        ("frauda", "inselaciune", "sms", "cod", "pin", "cvv", "banca", "date", "card"),
    ),
)

_SENTENCE_SPLIT_RE = re.compile(r"(?<=[.!?])\s+(?=[A-ZĂÂÎȘȚ0-9„\"])")


def _strip_accents(text: str) -> str:
    decomposed = unicodedata.normalize("NFD", text)
    stripped = "".join(ch for ch in decomposed if unicodedata.category(ch) != "Mn")
    return stripped.lower()


def _tokenize(text: str) -> list[str]:
    folded = _strip_accents(text)
    raw_tokens = re.findall(r"[a-zа-яё0-9]+", folded)
    tokens: list[str] = []
    for tok in raw_tokens:
        if len(tok) <= 1 and not tok.isdigit():
            continue
        if tok in _STOPWORDS:
            continue
        tokens.append(tok)
    return tokens


@dataclass
class KnowledgeChunk:
    doc_file: str
    title: str
    citation: str
    department: str
    source_url: str
    heading: str
    text: str
    tokens: list[str]
    heading_tokens: frozenset[str]
    is_statute_pdf: bool = False


@dataclass
class RetrievalMatch:
    chunk: KnowledgeChunk
    score: float


@dataclass
class KnowledgeAnswer:
    reply: str
    citation: str
    source_file: str
    score: float


def _parse_frontmatter(raw: str) -> tuple[dict[str, str], str]:
    meta: dict[str, str] = {}
    if raw.startswith("---\n"):
        end = raw.find("\n---\n", 4)
        if end != -1:
            fm = raw[4:end]
            for line in fm.splitlines():
                if ":" in line:
                    k, v = line.split(":", 1)
                    meta[k.strip().lower()] = v.strip()
            return meta, raw[end + 5 :].strip()
    return meta, raw.strip()


def _chunk_markdown(
    *,
    doc_file: str,
    meta: dict[str, str],
    body: str,
) -> list[KnowledgeChunk]:
    title = meta.get("title") or doc_file
    citation = meta.get("citation") or title
    department = (meta.get("department") or "ACCOUNT").upper()
    source_url = meta.get("source_url") or ""
    is_statute_pdf = "legea_114" in doc_file or len(body) > 40000

    sections: list[tuple[str, list[str]]] = []
    current_heading = title
    current_paras: list[str] = []

    for line in body.splitlines():
        s = line.strip()
        if not s:
            continue
        if s.startswith("# "):
            continue
        if s.startswith("## ") or s.startswith("### "):
            if current_paras:
                sections.append((current_heading, current_paras))
                current_paras = []
            current_heading = s.lstrip("#").strip()
            continue
        # Skip raw table-only rows (e.g. historical liquidation tables)
        if s.startswith("DENUMIREA BĂNCII") or s.startswith("TOTAL "):
            continue
        current_paras.append(s)

    if current_paras:
        sections.append((current_heading, current_paras))

    chunks: list[KnowledgeChunk] = []
    for heading, paras in sections:
        # Skip noisy bank-address directory sections on FGDSB
        if heading.startswith("B. C.") or heading.startswith("B.C.") or heading.endswith("S. A.") or heading.endswith("S.A."):
            continue
        if heading in ("Broșura FGDSB", "Cronograma nivelului de acoperire"):
            continue

        buf: list[str] = []
        buf_len = 0
        max_len = 850 if not is_statute_pdf else 750

        for para in paras:
            if buf and buf_len + len(para) > max_len:
                text = " ".join(buf)
                toks = _tokenize(f"{heading} {text}")
                if len(toks) >= 4:
                    chunks.append(
                        KnowledgeChunk(
                            doc_file=doc_file,
                            title=title,
                            citation=citation,
                            department=department,
                            source_url=source_url,
                            heading=heading,
                            text=text,
                            tokens=toks,
                            heading_tokens=frozenset(_tokenize(heading)),
                            is_statute_pdf=is_statute_pdf,
                        )
                    )
                buf = [para]
                buf_len = len(para)
            else:
                buf.append(para)
                buf_len += len(para) + 1

        if buf:
            text = " ".join(buf)
            toks = _tokenize(f"{heading} {text}")
            if len(toks) >= 4:
                chunks.append(
                    KnowledgeChunk(
                        doc_file=doc_file,
                        title=title,
                        citation=citation,
                        department=department,
                        source_url=source_url,
                        heading=heading,
                        text=text,
                        tokens=toks,
                        heading_tokens=frozenset(_tokenize(heading)),
                        is_statute_pdf=is_statute_pdf,
                    )
                )
    return chunks


class LocalKnowledgeRetriever:
    def __init__(self, knowledge_dir: Path = KNOWLEDGE_DIR) -> None:
        self.knowledge_dir = knowledge_dir
        self.chunks: list[KnowledgeChunk] = []
        self.files: list[str] = []
        self._idf: dict[str, float] = {}
        self._avgdl: float = 1.0
        self._loaded = False

    def reload(self) -> None:
        self.chunks = []
        self.files = []
        if not self.knowledge_dir.exists():
            self._loaded = True
            return

        for path in sorted(self.knowledge_dir.iterdir()):
            if not path.is_file() or path.name.startswith("_"):
                continue
            if path.suffix.lower() not in (".md", ".txt"):
                continue
            raw = path.read_text(encoding="utf-8", errors="replace")
            meta, body = _parse_frontmatter(raw)
            doc_chunks = _chunk_markdown(doc_file=path.name, meta=meta, body=body)
            if doc_chunks:
                self.files.append(path.name)
                self.chunks.extend(doc_chunks)

        n = len(self.chunks)
        if n > 0:
            df: dict[str, int] = {}
            total_len = 0
            for ch in self.chunks:
                total_len += len(ch.tokens)
                for tok in set(ch.tokens):
                    df[tok] = df.get(tok, 0) + 1
            self._avgdl = max(1.0, total_len / n)
            self._idf = {
                tok: math.log(1.0 + (n - freq + 0.5) / (freq + 0.5))
                for tok, freq in df.items()
            }
        self._loaded = True

    def _ensure_loaded(self) -> None:
        if not self._loaded:
            self.reload()

    def status(self) -> dict:
        self._ensure_loaded()
        return {
            "knowledge_dir": str(self.knowledge_dir),
            "files": list(self.files),
            "chunk_count": len(self.chunks),
        }

    def _expand_query(self, query: str) -> tuple[list[str], list[str]]:
        base_tokens = _tokenize(query)
        expanded: list[str] = []
        folded = _strip_accents(query)
        for pattern, extra in _QUERY_EXPANSIONS:
            if pattern.search(query) or pattern.search(folded):
                expanded.extend(extra)
        # Keep unique expansion tokens not already in base_tokens
        base_set = set(base_tokens)
        extra_unique = [t for t in dict.fromkeys(expanded) if t not in base_set]
        return base_tokens, extra_unique

    def search(
        self,
        query: str,
        *,
        department: str | None = None,
        top_k: int = 3,
    ) -> list[RetrievalMatch]:
        self._ensure_loaded()
        if not self.chunks or not query.strip():
            return []

        base_tokens, extra_tokens = self._expand_query(query)
        if not base_tokens and not extra_tokens:
            return []

        query_lower = _strip_accents(query)
        asks_legea_114 = "114" in query_lower or "moneda electronica" in query_lower
        asks_mia = "mia" in query_lower or "plati instant" in query_lower or "me2me" in query_lower
        asks_business = any(
            w in query_lower
            for w in ("juridic", "compani", "firma", "business", "afacer", "magazin electronic", "comerciant")
        )

        scored: list[RetrievalMatch] = []
        k1 = 1.4
        b = 0.7

        for ch in self.chunks:
            # Never return MIA Business FAQ unless the user asks about business/MIA
            if "persoane_juridice" in ch.doc_file and not (asks_business or asks_mia):
                continue
            # Never return MIA PF FAQ for CARD/CREDIT/ACCOUNT queries unless MIA is explicitly mentioned
            if "mia_bnm_faq" in ch.doc_file and department and department.upper() in ("CARD", "CREDIT", "ACCOUNT") and not asks_mia:
                continue
            dl = len(ch.tokens)
            tf: dict[str, int] = {}
            for tok in ch.tokens:
                tf[tok] = tf.get(tok, 0) + 1

            score = 0.0
            base_hits = 0

            for tok in base_tokens:
                freq = tf.get(tok, 0)
                if freq > 0:
                    base_hits += 1
                    idf = self._idf.get(tok, 1.0)
                    denom = freq + k1 * (1 - b + b * (dl / self._avgdl))
                    score += idf * ((freq * (k1 + 1)) / denom)
                    if tok in ch.heading_tokens:
                        score += idf * 1.15

            for tok in extra_tokens:
                freq = tf.get(tok, 0)
                if freq > 0:
                    idf = self._idf.get(tok, 0.8)
                    denom = freq + k1 * (1 - b + b * (dl / self._avgdl))
                    score += 0.42 * idf * ((freq * (k1 + 1)) / denom)
                    if tok in ch.heading_tokens:
                        score += 0.35 * idf

            if score <= 0:
                continue

            # Require at least one direct match or solid synonym overlap
            if base_hits == 0 and score < 3.0:
                continue

            # Department alignment boost (strongly prefer matching department)
            if department:
                dept_u = department.upper()
                if ch.department == dept_u:
                    score *= 1.65
                elif dept_u in ("CARD", "CREDIT", "ACCOUNT", "FRAUD") and ch.department != dept_u:
                    score *= 0.45

            # Prefer concise BNM/FGDSB/MIA guidance over dense legal PDF unless Legea 114 is explicitly asked
            if ch.is_statute_pdf and not asks_legea_114:
                score *= 0.55

            # Prefer FAQ Persoane Fizice unless business/juridice is mentioned
            if "persoane_juridice" in ch.doc_file and not asks_business:
                score *= 0.82
            elif "persoane_fizice" in ch.doc_file and not asks_business:
                score *= 1.12

            scored.append(RetrievalMatch(chunk=ch, score=round(score, 3)))

        scored.sort(key=lambda m: m.score, reverse=True)
        return scored[:top_k]

    def build_grounded_answer(
        self,
        query: str,
        *,
        department: str | None = None,
        min_score: float = 2.4,
    ) -> KnowledgeAnswer | None:
        matches = self.search(query, department=department, top_k=3)
        if not matches or matches[0].score < min_score:
            return None

        top = matches[0]
        chunk = top.chunk
        summary = _condense_to_sentences(chunk, query, max_sentences=3)
        if not summary:
            return None

        # Enrich concise FAQ answers (e.g. MIA comisioane + limite) with a second closely related chunk
        if (len(summary) < 160 or ("limit" in _strip_accents(query) and "limita" not in _strip_accents(summary))) and len(matches) > 1:
            for second in matches[1:]:
                if second.chunk.doc_file == chunk.doc_file and second.score >= top.score * 0.45:
                    extra = _condense_to_sentences(second.chunk, query, max_sentences=1)
                    if extra and extra.lower() not in summary.lower():
                        summary = f"{summary} {extra}"
                        break

        reply = f"{summary} (Sursă: {chunk.citation})"
        return KnowledgeAnswer(
            reply=reply,
            citation=chunk.citation,
            source_file=chunk.doc_file,
            score=top.score,
        )


def _clean_sentence(s: str) -> str:
    s = re.sub(r"\[\d+\]", "", s)
    s = re.sub(r"\s+", " ", s).strip()
    s = re.sub(r"^[-•*]\s*", "", s)
    s = re.sub(r"\s+([.,;:!?])", r"\1", s)
    if s and s[-1] not in ".!?":
        s += "."
    return s


def _condense_to_sentences(chunk: KnowledgeChunk, query: str, max_sentences: int = 3) -> str:
    raw = chunk.text.strip()
    # If the chunk starts lowercase (e.g. FGDSB "Nivelul de acoperire" -> "este de 200 000 lei..."),
    # prepend the clean heading so it reads as a natural Romanian sentence.
    if raw and raw[0].islower() and chunk.heading and not chunk.heading.endswith("?"):
        raw = f"{chunk.heading} {raw}"

    # Split cleanly on bullet markers (" - ") as well as sentence boundaries
    bullet_split = re.split(r"\s+-\s+", raw)
    candidates: list[str] = []
    for part in bullet_split:
        for s in _SENTENCE_SPLIT_RE.split(part):
            cleaned = _clean_sentence(s)
            # Filter out orphan short subheadings (e.g. "Modificări ale cadrului..., aplicabile din 2026.")
            if len(cleaned) >= 28 and not cleaned.startswith("Modificări ale cadrului"):
                candidates.append(cleaned)

    raw_sentences = candidates
    if not raw_sentences:
        return _clean_sentence(raw[:420])

    # If the chunk is already compact (<= max_sentences and <= 460 chars), keep it intact in order!
    joined_all = " ".join(raw_sentences[:max_sentences])
    if len(raw_sentences) <= max_sentences and len(joined_all) <= 480:
        return joined_all

    # Otherwise score each sentence against query + expanded terms and pick the best 2-3 in original order
    q_tokens = set(_tokenize(query))
    folded_q = _strip_accents(query)
    for pattern, extra in _QUERY_EXPANSIONS:
        if pattern.search(query) or pattern.search(folded_q):
            q_tokens.update(extra)

    indexed: list[tuple[int, float, str]] = []
    for idx, sent in enumerate(raw_sentences):
        s_toks = set(_tokenize(sent))
        overlap = len(q_tokens & s_toks)
        # Mild bonus for sentences containing concrete numbers/percentages (e.g. 200 000 lei, 40%, 80%, 5 000 lei)
        has_fact = 0.7 if re.search(r"\d", sent) else 0.0
        # Slight preference for lead sentence
        lead_bonus = 0.5 if idx == 0 else 0.0
        indexed.append((idx, overlap + has_fact + lead_bonus, sent))

    top_indices = sorted(
        [idx for idx, _, _ in sorted(indexed, key=lambda x: x[1], reverse=True)[:max_sentences]]
    )

    picked: list[str] = []
    total_chars = 0
    for idx in top_indices:
        s = raw_sentences[idx]
        if total_chars + len(s) > 540 and picked:
            break
        picked.append(s)
        total_chars += len(s) + 1

    return " ".join(picked) if picked else raw_sentences[0]


retriever = LocalKnowledgeRetriever()
