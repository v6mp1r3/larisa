"""Fake transcribe() and route(), with the inputs and outputs of docs/plans/README.md.

They only make the page work until the real ones arrive. Nothing here measures anything.
"""
import re
import wave

LABELS = ["CARD", "CREDIT", "TRANSFER", "APP", "FRAUD", "ACCOUNT", "HUMAN", "NONE"]
_KEYWORDS = {
    "CARD": r"card|карт|пин|bancomat",
    "CREDIT": r"credit|кредит|ипотек|рассроч",
    "TRANSFER": r"transfer|перевод|плат[её]ж|зарплат",
    "APP": r"aplica|приложени|парол|parol",
    "FRAUD": r"nu am făcut|не я|păcălit|fraud|мошен",
    "ACCOUNT": r"cont\b|счёт|выписк|депозит",
    "HUMAN": r"operator|оператор|om\b|человек|жалоб",
}


def transcribe(wav_path):
    """16 kHz mono WAV -> {"text": str, "seconds": float}. Ignores what was said."""
    with wave.open(str(wav_path)) as audio:
        assert audio.getframerate() == 16000 and audio.getnchannels() == 1
    return {"text": "Mi s-a blocat kartocika și nu pot să plătesc la magazin.", "seconds": 0.0}


def route(text):
    """Cleaned text -> {"department", "probability", "all": {label: float}, "action"}."""
    hits = {label: len(re.findall(pattern, text, re.I)) for label, pattern in _KEYWORDS.items()}
    weights = {label: 0.05 + hits.get(label, 0) for label in LABELS}
    total = sum(weights.values())
    scores = {label: w / total for label, w in weights.items()}
    department = max(scores, key=scores.get)
    if scores["FRAUD"] > 0.20:  # plan 1: fraud wins above a low limit
        department = "FRAUD"
    sure = any(hits.values()) and (department == "FRAUD" or scores[department] >= 0.6)
    if not any(hits.values()):
        department = "HUMAN"
    return {"department": department, "probability": scores[department], "all": scores,
            "action": "auto" if sure else "human"}
