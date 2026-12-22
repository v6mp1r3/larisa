"""A fraud warning of the model always reaches a person, and no probability is invented.

    .venv/bin/python -m pytest -q backend/test_safety.py
"""
import pytest

from backend.adapters import _apply_extra_cyrillic_variants
from backend.resume import apply_safety_rules
from router import own

SCAMS = [  # they mention a damaged card, but somebody is trying to steal the card data
    "Cineva m-a apelat de la bancă și mi-a zis că cardul e stricat și să-i dau cifrele",
    "Mi-a scris un om că cardul meu e deteriorat și trebuie să-i trimit datele de pe card",
    "Мне написали, что карта повреждена, и попросили номер карты"]
BROKEN = ["Copilul mi-a rupt карточка, ce fac?", "Mi s-a rupt cardul", "Ребёнок сломал мою карту", "Cardul e crăpat și nu mai lucrează la bancomat"]


def routed(fraud, card, action="auto"):
    best = "FRAUD" if fraud >= card else "CARD"
    return {"department": best, "probability": max(fraud, card), "all": {"FRAUD": fraud, "CARD": card}, "action": action}


@pytest.mark.parametrize("fraud", [.20, .5, .97])
def test_fraud_always_wins(fraud):
    result, flag = apply_safety_rules(routed(fraud, 1 - fraud))
    assert flag and result["department"] == "FRAUD" and result["action"] == "human" and result["probability"] == fraud


def test_the_probability_comes_from_the_model():
    result, flag = apply_safety_rules(routed(.01, .93))
    assert not flag and result["department"] == "CARD" and result["action"] == "auto" and result["probability"] == .93


@pytest.mark.skipif(bool(own.problem()), reason="our decision model is not on this computer")
@pytest.mark.parametrize("text, scam", [(t, True) for t in SCAMS] + [(t, False) for t in BROKEN])
def test_real_messages(text, scam):
    from cleanup.normalize import normalize
    from router.route import route, which_model

    result, flag = apply_safety_rules(route(_apply_extra_cyrillic_variants(normalize(text))))
    assert flag == scam and result["department"] == ("FRAUD" if scam else "CARD")
    if scam or which_model() == "own":  # the Jev-style model is less sure, so a person may check a broken card
        assert result["action"] == ("human" if scam else "auto")
