import math
import os
import re
import unicodedata
import wave
from typing import Callable

DEPARTMENTS = (
    "CARD",
    "CREDIT",
    "TRANSFER",
    "APP",
    "FRAUD",
    "ACCOUNT",
    "HUMAN",
    "NONE",
)

# Minimal hour-0 Latin-Russian normalization map used only in stub mode.
_STUB_WORD_MAP = {
    "kartocika": "карточка",
    "cartocica": "карточка",
    "karta": "карта",
    "prilojenie": "приложение",
    "paroli": "пароль",
    "dengi": "деньги",
    "perevod": "перевод",
    "kredit": "кредит",
    "vypiska": "выписка",
    "sciot": "счёт",
    "srocino": "срочно",
    "korocie": "короче",
}

_STUB_KEYWORDS: dict[str, tuple[str, ...]] = {
    "FRAUD": (
        "мошен", "украли", "спарт", "spart", "păcălit", "pacalit",
        "nu eu", "не я", "ссылка", "служба безопасности", "codul din spate",
        "код из sms", "код din sms", "scos bani", "scos деньги", "scam",
        "fraud", "fără acord", "cineva a intrat",
    ),
    "CARD": (
        "карточка", "карта", "card", "bancomat", "пин-код", "pin",
        "бесконтакт", "лимит", "blocat", "pierdut", "expir",
    ),
    "CREDIT": (
        "кредит", "credit", "ипотека", "ipotec", "взнос", "рассрочка",
        "процент", "досрочно", "пеня", "rată", "rata", "împrumut", "pogasesc",
    ),
    "TRANSFER": (
        "перевод", "transfer", "платёж", "plata", "iban", "зарплата",
        "salariu", "комиссия", "возврат", "квитанция", "автоплатёж", "trimis",
    ),
    "APP": (
        "приложение", "aplicaț", "aplicat", "пароль", "parol", "sms",
        "ошибка", "зависает", "обновлен", "internet banking", "аккаунт",
        "отпечаток", "логин", "login", "vход", "вход",
    ),
    "ACCOUNT": (
        "счёт", "cont", "выписка", "extras", "паспорт", "buletin",
        "фамилия", "депозит", "depozit", "доверенность", "справка", "посольств",
    ),
    "HUMAN": (
        "оператор", "operator", "робот", "robot", "жалоба", "plângere",
        "plangere", "om normal", "un om", "перезвонят", "по-русски",
    ),
    "NONE": (
        "пицца", "pizza", "погода", "vremea", "маршрутка", "farmaci",
        "велосипед", "горячая вода", "стиралка", "врач", "greșit номер",
    ),
}

_STUB_SAMPLE_TRANSCRIPTS = (
    "Bună ziua, mi s-a blocat карточка și nu pot să plătesc la magazin.",
    "M-a sunat cineva типа de la bancă și mi-a cerut код din SMS.",
    "Vreau să iau un кредит pentru mașină, какой процент aveți acum?",
    "Am trimis ieri деньги mamei și до сих пор nu au ajuns.",
    "Nu pot intra în приложение, зависает și gata.",
)
_stub_transcript_idx = 0


def stub_normalize(text: str) -> str:
    cleaned = unicodedata.normalize("NFC", text)
    cleaned = cleaned.replace("ş", "ș").replace("Ş", "Ș")
    cleaned = cleaned.replace("ţ", "ț").replace("Ţ", "Ț")
    cleaned = re.sub(r"\s+", " ", cleaned).strip()
    for latin, cyrillic in _STUB_WORD_MAP.items():
        cleaned = re.sub(rf"\b{re.escape(latin)}\b", cyrillic, cleaned, flags=re.IGNORECASE)
    return cleaned


def stub_route(text: str) -> dict:
    lowered = text.lower()
    logits: dict[str, float] = {}
    for dept in DEPARTMENTS:
        hits = sum(1 for kw in _STUB_KEYWORDS[dept] if kw in lowered)
        logits[dept] = 0.25 + hits * 2.1

    max_logit = max(logits.values())
    exps = {k: math.exp(v - max_logit) for k, v in logits.items()}
    total = sum(exps.values())
    probs = {k: round(v / total, 4) for k, v in exps.items()}

    top_dept = max(probs, key=probs.get)
    top_prob = probs[top_dept]
    action = "human" if (top_dept == "HUMAN" or top_prob < 0.60) else "auto"
    return {
        "department": top_dept,
        "probability": top_prob,
        "all": probs,
        "action": action,
    }


def stub_transcribe(wav_path: str) -> dict:
    global _stub_transcript_idx
    seconds = 0.0
    try:
        with wave.open(wav_path, "rb") as wf:
            frames = wf.getnframes()
            rate = wf.getframerate() or 16000
            seconds = round(frames / float(rate), 2)
    except Exception:
        seconds = 1.0

    text = _STUB_SAMPLE_TRANSCRIPTS[_stub_transcript_idx % len(_STUB_SAMPLE_TRANSCRIPTS)]
    _stub_transcript_idx += 1
    return {"text": text, "seconds": seconds}


class PipelineAdapters:
    """Loads live speech/cleanup/router modules when available, else uses stubs."""

    def __init__(self) -> None:
        force_stub = os.getenv("DEMO_STUB_MODE", "1").strip() == "1"
        self.status = {"speech": "stub", "cleanup": "stub", "router": "stub"}
        self._transcribe: Callable[[str], dict] = stub_transcribe
        self._normalize: Callable[[str], str] = stub_normalize
        self._route: Callable[[str], dict] = stub_route

        if not force_stub:
            self._load_live_modules()

    def _load_live_modules(self) -> None:
        try:
            from speech import transcribe as live_transcribe  # type: ignore

            self._transcribe = live_transcribe
            self.status["speech"] = "live"
        except Exception:
            pass

        try:
            from cleanup import normalize as live_normalize  # type: ignore

            self._normalize = live_normalize
            self.status["cleanup"] = "live"
        except Exception:
            pass

        try:
            from router import route as live_route  # type: ignore

            self._route = live_route
            self.status["router"] = "live"
        except Exception:
            pass

    def transcribe(self, wav_path: str) -> dict:
        return self._transcribe(wav_path)

    def normalize(self, text: str) -> str:
        return self._normalize(text)

    def route(self, text: str) -> dict:
        return self._route(text)


adapters = PipelineAdapters()
