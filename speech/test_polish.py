"""Run with: .venv/bin/python -m pytest speech/test_polish.py -q"""
import pytest

from speech.polish import polish


@pytest.mark.parametrize("text,also,expected", [
    ("am pierdut cartaceca, vă rog.", "Ампердут карточка, врог.", "Am pierdut карточка, vă rog."),
    ("am pierdut cartaceca.", "Am pierdut cartaca.", "Am pierdut cartaceca."),  # no proof: leave it alone
    ("vreau să închid contul.", "Вряу съ инкид контул.", "Vreau să închid contul."),  # Romanian in Cyrillic: ignored
    ("bună ziua, pot să plătesc?", "", "Bună ziua, pot să plătesc?"),
    ("", "", ""),
])
def test_polish(text, also, expected):
    assert polish(text, also) == expected


def test_combine():
    from speech.polish import combine

    assert combine("vreau să închid contu.", "Vreau să închid contul.", "") == "Vreau să închid contul."  # plain Romanian
    assert combine("mi s-au luat denghi doi raza.", "Mi s-au luat деньги два раза.", "") == "Mi s-au luat деньги doi раза."  # doi/два: too different


def test_endless_repetition_is_noticed():
    from speech.transcribe import is_stuck

    assert is_stuck("Vreau o карта zi zi zi zi zi zi zi") and not is_stuck("nu, nu, nu vreau asta deloc")
