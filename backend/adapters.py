import inspect
import math
import re
import sys
import threading
import unicodedata
import wave
from pathlib import Path
from typing import Callable

from backend.db import is_stub_mode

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
    """Practice mode (DEMO_STUB_MODE=1) uses stubs. Live mode uses the real models, all of them.

    In live mode a missing model stops the server with the reason. It never falls back to a stub:
    invented transcripts must not appear in a live demo.
    """

    def __init__(self) -> None:
        stub_mode = is_stub_mode()
        self.status = dict.fromkeys(("speech", "cleanup", "router"), "stub" if stub_mode else "live")
        self._transcribe: Callable[[str], dict] = stub_transcribe
        self._normalize: Callable[[str], str] = stub_normalize
        self._route: Callable[..., dict] = stub_route
        self._route_takes_also = False
        self._load: Callable[[], None] = lambda: None
        self._route_lock = threading.Lock()  # one message at a time on the GPU

        if not stub_mode:
            self._load_live_modules()

    def _load_live_modules(self) -> None:
        if str(REPO_ROOT) not in sys.path:
            sys.path.insert(0, str(REPO_ROOT))

        from cleanup.normalize import normalize
        from router.route import route, which_model
        from speech.transcribe import load, transcribe

        self._transcribe, self._normalize, self._route = transcribe, normalize, route
        self._route_takes_also = len(inspect.signature(route).parameters) >= 2
        self._load = load
        if which_model() == "backup":
            self.status["router"] = "live (backup model)"

    def warm_up(self) -> None:
        """Load the models at start-up, so the first customer does not wait for them."""
        self._load()
        self.route(self.normalize("test"))

    def transcribe(self, wav_path: str) -> dict:
        return self._transcribe(wav_path)

    def normalize(self, text: str) -> str:
        return self._normalize(text)

    def route(self, text: str, also: str = "") -> dict:
        with self._route_lock:
            if also and self._route_takes_also:
                return self._route(text, also)
            return self._route(text)


adapters = PipelineAdapters()
