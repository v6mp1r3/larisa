"""Download official Moldovan banking regulations (BNM, FGDSB, Legis.md)
into backend/knowledge/ as clean UTF-8 Markdown files for local retrieval.

Usage:
    python backend/scripts/fetch_bnm_docs.py
"""

from __future__ import annotations

import io
import json
import re
import ssl
import sys
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass
from datetime import datetime, timezone
from html import unescape
from pathlib import Path

try:
    from bs4 import BeautifulSoup
except ImportError:
    BeautifulSoup = None  # type: ignore[assignment]

try:
    from pypdf import PdfReader
except ImportError:
    PdfReader = None  # type: ignore[assignment]


KNOWLEDGE_DIR = Path(__file__).resolve().parents[1] / "knowledge"


@dataclass(frozen=True)
class SourceSpec:
    filename: str
    title: str
    citation: str
    department: str
    url: str
    kind: str = "html"  # "html" | "pdf"
    fallback_urls: tuple[str, ...] = ()


SOURCES: tuple[SourceSpec, ...] = (
    SourceSpec(
        filename="bnm_creditare_responsabila.md",
        title="BNM — Cerințele de creditare responsabilă (inclusiv HCE BNM nr. 60/2026)",
        citation="BNM — Cerințele de creditare responsabilă (HCE BNM nr. 60/2026)",
        department="CREDIT",
        url="https://www.bnm.md/ro/content/cerintele-de-creditare-responsabila",
        kind="html",
    ),
    SourceSpec(
        filename="legis_hce_bnm_60_2026_creditare.md",
        title="HCE BNM nr. 60/2026 — Regulamentul privind creditarea responsabilă",
        citation="HCE BNM nr. 60/2026 (Regulamentul privind creditarea responsabilă)",
        department="CREDIT",
        url="https://www.legis.md/cautare/getResults?doc_id=153521&lang=ro",
        kind="html",
        fallback_urls=("https://www.legis.md/cautare/downloadpdf/153521",),
    ),
    SourceSpec(
        filename="mia_bnm_faq_persoane_fizice.md",
        title="MIA Plăți Instant — Întrebări frecvente (Persoane Fizice)",
        citation="BNM — MIA Plăți Instant (FAQ Persoane Fizice)",
        department="TRANSFER",
        url="https://mia.bnm.md/ro/page/intrebari-frecvente-mia-persoane-fizice",
        kind="html",
    ),
    SourceSpec(
        filename="mia_bnm_faq_persoane_juridice.md",
        title="MIA Plăți Instant — Întrebări frecvente (Persoane Juridice)",
        citation="BNM — MIA Plăți Instant (FAQ Persoane Juridice)",
        department="TRANSFER",
        url="https://mia.bnm.md/ro/page/intrebari-frecvente-mia-persoane-juridice",
        kind="html",
    ),
    SourceSpec(
        filename="fgdsb_garantare_depozite.md",
        title="FGDSB — Garantarea depozitelor bancare (Legea nr. 160/2023)",
        citation="FGDSB — Legea nr. 160/2023 privind garantarea depozitelor",
        department="ACCOUNT",
        url="https://fgdsb.md/pentru-deponenti/",
        kind="html",
    ),
    SourceSpec(
        filename="legis_regulament_carduri_plata.md",
        title="Carduri de plată — Reglementări și siguranța utilizării (BNM)",
        citation="BNM — Recomandări și reguli privind cardurile de plată",
        department="CARD",
        url="https://www.legis.md/cautare/downloadpdf/86170",
        kind="pdf",
        fallback_urls=(
            "https://www.bnm.md/ro/content/recomandari-pentru-sporirea-sigurantei-utilizarea-cardului-de-plata",
        ),
    ),
    SourceSpec(
        filename="legis_legea_114_2012_servicii_plata.md",
        title="Legea nr. 114/2012 cu privire la serviciile de plată și moneda electronică",
        citation="Legea nr. 114/2012 cu privire la serviciile de plată și moneda electronică",
        department="TRANSFER",
        url="https://www.legis.md/cautare/getResults?doc_id=139642&lang=ro",
        kind="html",
        fallback_urls=(
            "https://www.bnm.md/files/Legea%20nr_114-2012%20(RO).pdf",
        ),
    ),
    SourceSpec(
        filename="bnm_protectie_fraude.md",
        title="BNM — Cum te protejezi de fraude și tentativele de înșelăciune",
        citation="BNM — Ghid antifraudă pentru consumatori",
        department="FRAUD",
        url="https://www.bnm.md/ro/content/cum-te-protejezi-de-fraude-si-tentativele-de-inselaciune",
        kind="html",
    ),
)


def normalize_diacritics(text: str) -> str:
    return (
        text.replace("ş", "ș")
        .replace("Ş", "Ș")
        .replace("ţ", "ț")
        .replace("Ţ", "Ț")
        .replace("\u00a0", " ")
        .replace("\r\n", "\n")
        .replace("\r", "\n")
    )


def fetch_bytes(url: str, timeout: int = 35) -> tuple[bytes, str]:
    parsed = urllib.parse.urlsplit(url)
    safe_path = urllib.parse.quote(urllib.parse.unquote(parsed.path), safe="/:@!$&'()*+,;=-._~")
    safe_url = urllib.parse.urlunsplit((parsed.scheme, parsed.netloc, safe_path, parsed.query, parsed.fragment))

    req = urllib.request.Request(
        safe_url,
        headers={
            "User-Agent": (
                "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                "AppleWebKit/537.36 (KHTML, like Gecko) "
                "Chrome/124.0.0.0 Safari/537.36"
            ),
            "Accept": "text/html,application/xhtml+xml,application/pdf,*/*;q=0.8",
            "Accept-Language": "ro-MD,ro;q=0.9,en;q=0.7",
        },
    )
    ctx = ssl.create_default_context()
    with urllib.request.urlopen(req, timeout=timeout, context=ctx) as resp:
        data = resp.read()
        content_type = (resp.headers.get("Content-Type") or "").lower()
        return data, content_type


def extract_pdf_text(raw_bytes: bytes) -> str:
    if PdfReader is None:
        raise RuntimeError("pypdf is not installed.")
    reader = PdfReader(io.BytesIO(raw_bytes))
    pages: list[str] = []
    for idx, page in enumerate(reader.pages, start=1):
        txt = (page.extract_text() or "").strip()
        if txt:
            pages.append(f"## Pagina {idx}\n\n{txt}")
    return clean_extracted_text("\n\n".join(pages))


def extract_html_text(raw_bytes: bytes, content_type: str = "") -> str:
    charset = "utf-8"
    m = re.search(r"charset=([\w-]+)", content_type)
    if m:
        charset = m.group(1)
    try:
        html = raw_bytes.decode(charset, errors="replace")
    except LookupError:
        html = raw_bytes.decode("utf-8", errors="replace")

    if BeautifulSoup is None:
        text = re.sub(r"<(script|style|noscript)[^>]*>.*?</\1>", " ", html, flags=re.S | re.I)
        text = re.sub(r"<[^>]+>", "\n", text)
        return clean_extracted_text(unescape(text))

    soup = BeautifulSoup(html, "html.parser")
    for tag in soup(["script", "style", "noscript", "svg", "iframe", "nav", "footer", "header", "form"]):
        tag.decompose()

    # Prefer the exact main article body container first (including Drupal 7 .field-name-body on bnm.md)
    candidates = [
        soup.select_one(".field-name-body"),
        soup.select_one("#document-content"),
        soup.select_one(".document-content"),
        soup.select_one(".doc-content"),
        soup.select_one(".field--name-body"),
        soup.select_one(".node__content"),
        soup.select_one(".entry-content"),
        soup.select_one("main"),
        soup.select_one("article"),
        soup.select_one("#content"),
        soup.body,
    ]
    container = next((c for c in candidates if c is not None and len(c.get_text(" ", strip=True)) > 200), soup)

    lines: list[str] = []
    for el in container.find_all(["h1", "h2", "h3", "h4", "p", "li", "tr", "dt", "dd"]):
        if el.name == "p" and el.find_parent(["li", "td", "th"]):
            continue
        text = re.sub(r"\s+", " ", el.get_text(" ", strip=True)).strip()
        if not text or len(text) < 3:
            continue
        if el.name in ("h1", "h2"):
            lines.append(f"\n## {text}\n")
        elif el.name in ("h3", "h4"):
            lines.append(f"\n### {text}\n")
        elif el.name == "li":
            lines.append(f"- {text}")
        else:
            lines.append(text)

    if len("\n".join(lines)) < 250:
        raw_text = container.get_text("\n", strip=True)
        return clean_extracted_text(raw_text)

    return clean_extracted_text("\n".join(lines))


def clean_extracted_text(text: str) -> str:
    text = normalize_diacritics(text)
    lines = [re.sub(r"[ \t]+", " ", ln).strip() for ln in text.split("\n")]
    out: list[str] = []
    prev_nonempty = ""
    blank_run = 0
    for ln in lines:
        if not ln:
            blank_run += 1
            if blank_run <= 1 and out:
                out.append("")
            continue
        blank_run = 0
        if ln == prev_nonempty:
            continue
        prev_nonempty = ln
        out.append(ln)
    return "\n".join(out).strip()


def looks_blocked_or_empty(text: str) -> bool:
    if len(text.strip()) < 220:
        return True
    lower = text[:2000].lower()
    block_markers = (
        "checking your browser",
        "verify you are human",
        "cloudflare",
        "enable javascript and cookies",
        "just a moment...",
        "captcha",
    )
    return any(m in lower for m in block_markers)


def download_source(spec: SourceSpec) -> dict:
    urls_to_try = (spec.url, *spec.fallback_urls)
    last_error = ""

    for idx, url in enumerate(urls_to_try):
        try:
            raw_bytes, content_type = fetch_bytes(url)
            is_pdf = (
                "application/pdf" in content_type
                or raw_bytes[:5] == b"%PDF-"
                or url.lower().endswith(".pdf")
            )
            body = extract_pdf_text(raw_bytes) if is_pdf else extract_html_text(raw_bytes, content_type)
            if looks_blocked_or_empty(body):
                last_error = f"Empty or gated response ({len(body)} chars) from {url}"
                continue

            header = (
                f"---\n"
                f"title: {spec.title}\n"
                f"citation: {spec.citation}\n"
                f"department: {spec.department}\n"
                f"source_url: {url}\n"
                f"fetched_at: {datetime.now(timezone.utc).isoformat()}\n"
                f"---\n\n"
                f"# {spec.title}\n\n"
            )
            dest = KNOWLEDGE_DIR / spec.filename
            dest.write_text(header + body + "\n", encoding="utf-8")
            return {
                "filename": spec.filename,
                "status": "ok" if idx == 0 else "ok_fallback",
                "primary_url": spec.url,
                "used_url": url,
                "chars": len(body),
            }
        except (urllib.error.URLError, TimeoutError, RuntimeError, OSError) as exc:
            last_error = f"{type(exc).__name__}: {exc}"

    return {
        "filename": spec.filename,
        "status": "failed",
        "primary_url": spec.url,
        "used_url": spec.url,
        "error": last_error,
    }


def main() -> int:
    KNOWLEDGE_DIR.mkdir(parents=True, exist_ok=True)
    results: list[dict] = []
    for spec in SOURCES:
        res = download_source(spec)
        results.append(res)
        status = res["status"]
        detail = f"{res.get('chars', 0)} chars ({res['used_url']})" if status.startswith("ok") else res.get("error", "")
        print(f"[{status.upper():11}] {spec.filename} -> {detail}")

    manifest_path = KNOWLEDGE_DIR / "_manifest.json"
    manifest_path.write_text(json.dumps(results, ensure_ascii=False, indent=2), encoding="utf-8")
    ok_count = sum(1 for r in results if r["status"].startswith("ok"))
    print(f"\nDownloaded {ok_count}/{len(results)} documents into {KNOWLEDGE_DIR}")
    return 0 if ok_count > 0 else 1


if __name__ == "__main__":
    sys.exit(main())
