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
    "nalicica": "наличка",
    "nalicika": "наличка",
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
        "код из sms", "код din sms", "codul din sms", "codul de sms",
        "m-a sunat", "m a sunat", "cerut cod", "scos bani", "scos деньги",
        "scam", "fraud", "fără acord", "cineva a intrat",
    ),
    "CARD": (
        "карточка", "карта", "card", "card de credit", "card credit", "card de debit",
        "bancomat", "пин-код", "pin", "бесконтакт", "лимит", "blocat", "blochez",
        "pierdut", "furat", "expir", "наличка", "numerar", "retrag", "scot", "cashback",
    ),
    "CREDIT": (
        "кредит", "credit", "ипотека", "ipotec", "взнос", "рассрочка",
        "процент", "досрочно", "пеня", "rată", "rata", "împrumut",
        "imprumut", "pogasesc", "adeverin", "salariu", "responsabil",
        "rsdv", "rcg", "îndatorar", "indatorar", "bonitat", "leasing",
        "60/2026", "imobiliar",
    ),
    "TRANSFER": (
        "перевод", "transfer", "платёж", "plata", "plăți", "plati", "iban",
        "зарплата", "комиссия", "возврат", "квитанция", "автоплатёж",
        "trimis", "factur", "recurent", "între conturi", "intre conturi",
        "mia", "instant", "me2me", "114/2012",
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
        "euro", "dolar", "usd", "ron", "fgdsb", "garant", "deponent",
        "acoperire", "160/2023",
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


# Extra phonetic Moldovan/Russian variants caught by live STT (applied in backend only;
# cleanup/words.csv stays untouched so router/own/model.safetensors cleanup_version matches).
_EXTRA_RO_RU_VARIANTS: tuple[tuple[re.Pattern[str], str], ...] = (
    (re.compile(r"\b(cortocik[aă]|cortocic[aă]|cartochic[aă]|cartocik[aă]|carto[șs]c[aă]|carto[șs]k[aă]|cartofc[aă]|cartof[aă]|kartochk[aă])\b", re.I), "карточка"),
    (re.compile(r"\b(spravc[aă]|spravk[aă]|scravc[aă])\b", re.I), "справка"),
    (re.compile(r"\b(nalicic[aă]|nalicik[aă]|nali[șs]c[aă]|nalishk[aă])\b", re.I), "наличка"),
    (re.compile(r"\b(sosedk[aă]|sosedc[aă]|sasedk[aă]|sasedc[aă])\b", re.I), "соседка"),
)


def _apply_extra_cyrillic_variants(text: str) -> str:
    out = text
    for pat, cyr in _EXTRA_RO_RU_VARIANTS:
        out = pat.sub(cyr, out)
    return out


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
        self._route_lock = threading.Lock()  # one message at a time on the GPU/CPU
        self._stt_lock = threading.Lock()
        self._fw_model = None
        self._joint_model = None

        if not stub_mode:
            self._load_live_modules()

    def _has_joint_speech_cache(self) -> bool:
        import os

        hub_env = os.getenv("HUGGINGFACE_HUB_CACHE")
        if hub_env:
            hf_hub = Path(hub_env)
        elif os.getenv("HF_HOME"):
            hf_hub = Path(os.environ["HF_HOME"]) / "hub"
        else:
            hf_hub = Path.home() / ".cache" / "huggingface" / "hub"
        required = (
            hf_hub / "models--openai--whisper-large-v3-turbo",
            hf_hub / "models--FraPiz--whisper-large-v3-turbo-moldovan-romanian",
        )
        joint_dir = REPO_ROOT / "speech" / "joint"
        has_adapters = all((joint_dir / n / "adapter_model.safetensors").exists() for n in ("A", "B"))
        has_bases = all((p / "snapshots").exists() and any((p / "snapshots").glob("*")) for p in required)
        return has_adapters and has_bases

    def _read_wav_16k_float(self, wav_path: str):
        import numpy as np

        with wave.open(wav_path, "rb") as wf:
            sr = wf.getframerate() or 16000
            channels = wf.getnchannels() or 1
            pcm = np.frombuffer(wf.readframes(wf.getnframes()), dtype=np.int16).astype(np.float32) / 32768.0
        if channels > 1:
            pcm = pcm.reshape(-1, channels).mean(axis=1)
        if sr != 16000 and len(pcm) > 0:
            x_old = np.linspace(0.0, 1.0, len(pcm), endpoint=False)
            x_new = np.linspace(0.0, 1.0, max(1, int(len(pcm) * 16000 / sr)), endpoint=False)
            pcm = np.interp(x_new, x_old, pcm).astype(np.float32)
        return pcm

    def _load_joint_speech(self) -> None:
        if self._joint_model is not None:
            return
        import numpy as np
        from speech.joint import JointSpeech

        self._joint_model = JointSpeech()
        self._joint_model.transcribe([np.zeros(16000, np.float32)])
        self.status["speech"] = "live (speech/joint · Moldovan RO+RU)"

    def _transcribe_joint_speech(self, wav_path: str) -> dict:
        import time
        import numpy as np

        start = time.perf_counter()
        pcm = self._read_wav_16k_float(wav_path)
        if len(pcm) == 0 or float(np.sqrt(np.mean(pcm * pcm))) < 0.003:
            return {"text": "", "also": "", "seconds": round(time.perf_counter() - start, 2)}

        max_part = 28 * 16000
        parts = [pcm[i : i + max_part] for i in range(0, len(pcm), max_part)]

        with self._stt_lock:
            self._load_joint_speech()
            assert self._joint_model is not None
            texts: list[str] = []
            for part in parts:
                text = ""
                for only in (None, "A", "B"):
                    cand = self._joint_model.transcribe([part], only)[0][0].strip()
                    words = cand.lower().split()
                    stuck = any(len(set(words[i : i + 6])) == 1 for i in range(len(words) - 5))
                    if cand and not stuck:
                        text = cand
                        break
                if text:
                    texts.append(text)

        joined = " ".join(texts).strip()
        if joined:
            joined = joined[:1].upper() + joined[1:]
        return {"text": joined, "also": "", "seconds": round(time.perf_counter() - start, 2)}

    def _load_faster_whisper(self) -> None:
        if self._fw_model is not None:
            return
        import os
        from faster_whisper import WhisperModel

        threads = min(10, max(4, (os.cpu_count() or 8) // 2))
        candidates = (
            ("deepdml/faster-whisper-large-v3-turbo-ct2", "faster-whisper-large-v3-turbo"),
            ("small", "faster-whisper-small"),
            ("large-v3", "faster-whisper-large-v3"),
        )
        for model_name, label in candidates:
            try:
                self._fw_model = WhisperModel(
                    model_name,
                    device="cpu",
                    compute_type="int8",
                    cpu_threads=threads,
                    local_files_only=True,
                )
                self.status["speech"] = f"live ({label})"
                return
            except Exception:
                continue
        raise RuntimeError(
            "No offline Whisper model found in local HuggingFace cache "
            "(expected faster-whisper-large-v3-turbo, small, or large-v3)."
        )

    def _transcribe_faster_whisper(self, wav_path: str) -> dict:
        import time
        import numpy as np

        start = time.perf_counter()
        with wave.open(wav_path, "rb") as wf:
            sr = wf.getframerate() or 16000
            channels = wf.getnchannels() or 1
            pcm = np.frombuffer(wf.readframes(wf.getnframes()), dtype=np.int16).astype(np.float32) / 32768.0
        if channels > 1:
            pcm = pcm.reshape(-1, channels).mean(axis=1)
        if sr != 16000 and len(pcm) > 0:
            x_old = np.linspace(0.0, 1.0, len(pcm), endpoint=False)
            x_new = np.linspace(0.0, 1.0, max(1, int(len(pcm) * 16000 / sr)), endpoint=False)
            pcm = np.interp(x_new, x_old, pcm).astype(np.float32)

        # Skip pure silence cleanly
        if len(pcm) == 0 or float(np.sqrt(np.mean(pcm * pcm))) < 0.003:
            return {"text": "", "also": "", "seconds": round(time.perf_counter() - start, 2)}

        # IMPORTANT: Keep hotwords strictly Latin script! Cyrillic hotwords bias Whisper
        # into transliterating the entire Romanian sentence into Cyrillic letters.
        # cleanup/normalize.py converts Latin Russian loanwords (cartocika, spravcă, etc.)
        # cleanly into Cyrillic right after transcription.
        moldovan_hotwords = (
            "cartocika, spravcă, nalicica, sosedka, bancomat, "
            "Nistru Banca, MIA, FGDSB, BNM, IBAN, CVV, MDL, Chișinău"
        )
        with self._stt_lock:
            self._load_faster_whisper()
            assert self._fw_model is not None
            segments, _info = self._fw_model.transcribe(
                pcm,
                language="ro",
                beam_size=2,
                vad_filter=True,
                condition_on_previous_text=False,
                hotwords=moldovan_hotwords,
            )
            text = " ".join(seg.text.strip() for seg in segments if seg.text.strip()).strip()
            # Retry without VAD if VAD trimmed a very short utterance
            if not text:
                segments, _info = self._fw_model.transcribe(
                    pcm,
                    language="ro",
                    beam_size=2,
                    vad_filter=False,
                    condition_on_previous_text=False,
                    hotwords=moldovan_hotwords,
                )
                text = " ".join(seg.text.strip() for seg in segments if seg.text.strip()).strip()

        return {"text": text, "also": "", "seconds": round(time.perf_counter() - start, 2)}

    def _load_live_modules(self) -> None:
        if str(REPO_ROOT) not in sys.path:
            sys.path.insert(0, str(REPO_ROOT))

        from cleanup.normalize import normalize
        from router.route import route, which_model

        self._normalize = normalize
        self._route = route
        self._route_takes_also = len(inspect.signature(route).parameters) >= 2
        self.status["cleanup"] = "live (cleanup/normalize.py)"
        self.status["router"] = {
            "jev": "live (Jev-style model, router/system_one)",
            "own": "live (router/own/model.safetensors)",
        }.get(which_model(), "live (backup model)")

        if self._has_joint_speech_cache():
            self._transcribe = self._transcribe_joint_speech
            self._load = self._load_joint_speech
            self.status["speech"] = "live (speech/joint · Moldovan RO+RU)"
        else:
            import shutil

            used_native_speech = False
            if shutil.which("ffmpeg"):
                try:
                    from speech.transcribe import load, transcribe

                    self._transcribe = transcribe
                    self._load = load
                    self.status["speech"] = "live (speech/transcribe)"
                    used_native_speech = True
                except Exception:
                    used_native_speech = False
            if not used_native_speech:
                self._transcribe = self._transcribe_faster_whisper
                self._load = self._load_faster_whisper
                self.status["speech"] = "live (faster-whisper)"

    def warm_up(self) -> None:
        """Load the models at start-up, so the first customer does not wait for them."""
        self._load()
        self.route(self.normalize("test"))

    def transcribe(self, wav_path: str) -> dict:
        return self._transcribe(wav_path)

    def normalize(self, text: str) -> str:
        return _apply_extra_cyrillic_variants(self._normalize(text))

    def route(self, text: str, also: str = "") -> dict:
        with self._route_lock:
            if also and self._route_takes_also:
                return self._route(text, also)
            return self._route(text)


adapters = PipelineAdapters()
