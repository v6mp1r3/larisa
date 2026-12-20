"""100% local offline Romanian female neural TTS powered by Piper ONNX voices."""

from __future__ import annotations

import io
import os
import re
import threading
import wave
from pathlib import Path

TTS_MODELS_DIR = Path(__file__).resolve().parent / "tts_models"

VOICE_CATALOG: tuple[dict[str, str], ...] = (
    {"id": "raluca", "label": "Raluca", "file": "ro_RO-raluca-high.onnx", "note": "Clar · literar (High)"},
)

_lock = threading.Lock()
_voices: dict[str, object] = {}


def list_available_voices() -> list[dict[str, str]]:
    available: list[dict[str, str]] = []
    for entry in VOICE_CATALOG:
        if (TTS_MODELS_DIR / entry["file"]).is_file():
            available.append({"id": entry["id"], "label": entry["label"], "note": entry["note"]})
    return available


def is_tts_available() -> bool:
    env = os.getenv("LARISA_TTS_MODEL")
    if env and Path(env).is_file():
        return True
    return len(list_available_voices()) > 0


def _resolve_model_path(voice_id: str | None) -> tuple[str, Path]:
    if voice_id:
        vid = voice_id.strip().lower()
        for entry in VOICE_CATALOG:
            if entry["id"] == vid:
                p = TTS_MODELS_DIR / entry["file"]
                if p.is_file():
                    return vid, p

    env = os.getenv("LARISA_TTS_MODEL")
    if env and Path(env).is_file():
        return "custom", Path(env)

    for entry in VOICE_CATALOG:
        p = TTS_MODELS_DIR / entry["file"]
        if p.is_file():
            return entry["id"], p

    raise RuntimeError(f"No Romanian TTS ONNX model found in {TTS_MODELS_DIR}")


def _get_voice(voice_id: str | None = None):
    resolved_id, model_path = _resolve_model_path(voice_id)
    if resolved_id in _voices:
        return _voices[resolved_id]
    with _lock:
        if resolved_id in _voices:
            return _voices[resolved_id]
        try:
            from piper_tts import PiperVoice
        except ImportError:
            from piper import PiperVoice
        _voices[resolved_id] = PiperVoice.load(str(model_path))
        return _voices[resolved_id]


def prepare_romanian_speech_text(text: str) -> str:
    """Normalizes abbreviations, English terms, and citations so Romanian neural TTS
    always speaks pure, natural Romanian with a Romanian accent."""
    s = text.strip()
    # Drop parenthetical source tags anywhere in the text and placeholder phone digits from spoken TTS
    s = re.sub(r"\s*\(surs[aă]:[^)]*\)", "", s, flags=re.IGNORECASE).strip()
    s = re.sub(r"\s*\((?:CARD|CREDIT|TRANSFER|ACCOUNT|APP|FRAUD|HUMAN|NONE)\)", "", s)
    s = re.sub(r"\s*\(\+373\s*XX\s*XXX\s*XXX\)", "", s)
    s = re.sub(r"\+373\s*XX\s*XXX\s*XXX", "numărul de suport al băncii", s)
    s = re.sub(r"https?://\S+", "", s)
    s = s.replace("**", "")
    s = s.replace("→", ", apoi ")
    replacements = (
        (r"\bNistru\s+Online\s+Banking\b", "aplicația bancară Nistru"),
        (r"\bOnline\s+Banking\b", "aplicația bancară online"),
        (r"\binternet-banking\b", "aplicația bancară online"),
        (r"\bmobile-banking\b", "aplicația mobilă"),
        (r"\b(?:prin\s+|cu\s+)?Apple\s+Pay\s*(?:/|sau)\s*Google\s+Pay\b", "cu telefonul"),
        (r"\b(?:prin\s+|cu\s+)?Apple\s+Pay\b", "cu telefonul"),
        (r"\b(?:prin\s+|cu\s+)?Google\s+Pay\b", "cu telefonul"),
        (r"\bnistrubanca\.md\b", "site-ul nistru banca punct em de"),
        (r"\bSWIFT/SEPA\b", "internațional"),
        (r"\bSWIFT\b", "bancar internațional"),
        (r"\b3D-?\s*Secure\b", "securitate trei de"),
        (r"\b24/7/365\b", "non-stop"),
        (r"\b24/7\b", "non-stop"),
        (r"\bMDL\b", "lei"),
        (r"\bEUR\b", "euro"),
        (r"\bUSD\b", "dolari americani"),
        (r"\bRON\b", "lei românești"),
        (r"\bBNM\b", "Banca Națională"),
        (r"\bFGDSB\b", "Fondul de garantare a depozitelor"),
        (r"\bRSDV\b", "rata de îndatorare"),
        (r"\bRCG\b", "raportul dintre credit și garanție"),
        (r"\bMIA\b", "Mia"),
        (r"\bIBAN\b", "iban"),
        (r"\bSMS\b", "mesaj text"),
        (r"\bPIN\b", "pin"),
        (r"\bATM(?:-uri)?\b", "bancomat"),
        (r"\bPOS-terminal\w*", "terminalul de plată"),
        (r"\bCVV2/CVC2/CID\b", "codul de securitate de pe spatele cardului"),
        (r"\bCVV\b", "codul de securitate"),
        (r"\bFRAUD\b", "fraudă"),
        (r"\bHCE\b", "hotărârea"),
        (r"\bnr\.\s*", "numărul "),
        (r"\bbd\.\s*", "bulevardul "),
        (r"\bstr\.\s*", "strada "),
        (r"\bmax\.\s*", "maximum "),
        (r"\bmin\.\s*", "minimum "),
        (r"%", " la sută"),
    )
    for pattern, repl in replacements:
        s = re.sub(pattern, repl, s, flags=re.IGNORECASE if pattern.startswith(r"\b(Online|Apple|Google|internet|mobile|nistrubanca|nr|bd|str|max|min)") else 0)
    s = re.sub(r"\s+", " ", s).strip()
    if len(s) > 950:
        cut = s.rfind(".", 0, 950)
        s = s[: cut + 1] if cut > 200 else s[:950].rstrip() + "."
    return s


def warm_up_tts() -> None:
    """Preload the local Romanian Piper ONNX voice on server startup."""
    if is_tts_available():
        try:
            _get_voice("raluca")
        except Exception:
            pass


def synthesize_romanian_wav(text: str, voice_id: str | None = None) -> bytes:
    spoken = prepare_romanian_speech_text(text)
    if not spoken:
        raise ValueError("Empty text for TTS.")
    voice = _get_voice(voice_id)
    syn_config = None
    try:
        from piper.config import SynthesisConfig

        syn_config = SynthesisConfig(length_scale=0.92)
    except Exception:
        syn_config = None
    buf = io.BytesIO()
    with _lock:
        with wave.open(buf, "wb") as wf:
            if syn_config is not None:
                voice.synthesize_wav(spoken, wf, syn_config=syn_config)
            else:
                voice.synthesize_wav(spoken, wf)
    return buf.getvalue()
