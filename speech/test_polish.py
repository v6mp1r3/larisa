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
