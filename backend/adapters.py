import inspect
import math
import os
import re
import sys
import unicodedata
import wave
from pathlib import Path
from typing import Callable

REPO_ROOT = Path(__file__).resolve().parents[1]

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
    "nalisca": "наличка",
    "nalișca": "наличка",
    "spravca": "справка",
    "spravcă": "справка",
    "prilojenie": "приложение",
    "paroli": "пароль",
    "dengi": "деньги",
    "perevod": "перевод",
    "kredit": "кредит",
    "vypiska": "выписка",
    "sciot": "счёт",
    "srocino": "срочно",
    "korocie": "короче",
    "otpusk": "отпуск",
    "straf": "штраф",
    "ștraf": "штраф",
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
        "бесконтакт", "лимит", "blocat", "blochez", "pierdut", "furat",
        "expir", "наличка", "numerar", "retrag", "scot", "cashback",
    ),
    "CREDIT": (
        "кредит", "credit", "ипотека", "ipotec", "взнос", "рассрочка",
        "процент", "досрочно", "пеня", "rată", "rata", "împrumut",
        "imprumut", "pogasesc", "adeverin", "salariu",
    ),
    "TRANSFER": (
        "перевод", "transfer", "платёж", "plata", "plăți", "plati", "iban",
        "зарплата", "комиссия", "возврат", "квитанция", "автоплатёж",
        "trimis", "factur", "recurent", "între conturi", "intre conturi",
    ),
    "APP": (
        "приложение", "aplicaț", "aplicat", "пароль", "parol", "sms",
        "ошибка", "зависает", "обновлен", "internet banking", "аккаунт",
        "отпечаток", "логин", "login", "vход", "вход",
    ),
    "ACCOUNT": (
        "счёт", "cont", "выписка", "extras", "паспорт", "buletin",
        "фамилия", "депозит", "depozit", "tezaur", "dobând", "doband",
        "доверенность", "справка", "посольств", "curs", "valutar",
        "euro", "dolar", "usd", "ron",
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
        logits[dept] = 0.25 + hits * 3.0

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
        self._route: Callable[..., dict] = stub_route
        self._route_takes_also = False

        if not force_stub:
            self._load_live_modules()

    def _load_live_modules(self) -> None:
        if str(REPO_ROOT) not in sys.path:
            sys.path.insert(0, str(REPO_ROOT))

        for mod_name, attr in (("speech.transcribe", "transcribe"), ("speech", "transcribe")):
            try:
                mod = __import__(mod_name, fromlist=[attr])
                fn = getattr(mod, attr, None)
                if callable(fn):
                    self._transcribe = fn
                    self.status["speech"] = "live"
                    break
            except Exception:
                continue

        for mod_name, attr in (("cleanup.normalize", "normalize"), ("cleanup", "normalize")):
            try:
                mod = __import__(mod_name, fromlist=[attr])
                fn = getattr(mod, attr, None)
                if callable(fn):
                    self._normalize = fn
                    self.status["cleanup"] = "live"
                    break
            except Exception:
                continue

        for mod_name, attr in (("router.route", "route"), ("router", "route")):
            try:
                mod = __import__(mod_name, fromlist=[attr])
                fn = getattr(mod, attr, None)
                if callable(fn):
                    self._route = fn
                    self._route_takes_also = len(inspect.signature(fn).parameters) >= 2
                    self.status["router"] = "live"
                    break
            except Exception:
                continue

    def transcribe(self, wav_path: str) -> dict:
        return self._transcribe(wav_path)

    def normalize(self, text: str) -> str:
        return self._normalize(text)

    def route(self, text: str, also: str = "") -> dict:
        if also and self._route_takes_also:
            return self._route(text, also)
        return self._route(text)


adapters = PipelineAdapters()
