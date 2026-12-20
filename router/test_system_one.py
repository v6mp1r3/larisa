"""The request and answer format of the Jev-style model. The first part needs no model file.

    .venv/bin/python -m pytest -q router/test_system_one.py
"""
import pytest

from router import system_one as s

needs_model = pytest.mark.skipif(not s.FILE.exists(), reason="router/system_one/model.safetensors is not on this computer")
BANK = {"CARD": "Lost or blocked bank card, PIN code", "CREDIT": "Loans, interest", "FRAUD": "Scam calls, shared codes, stolen money"}


@pytest.mark.parametrize("request_", [
    {}, {"state": "salut"}, {"state": "salut", "questions": {}}, {"state": "salut", "questions": {"a": {"type": "locate"}}},
    {"state": "salut", "questions": {"a": {"type": "choice"}}}, {"state": "salut", "questions": {"a": {"type": "choice", "criteria": {}}}},
    {"state": "salut", "questions": {"a": {"type": "score", "criteria": ["one"]}}},
    {"state": "salut", "images": ["x"], "questions": {"a": {"type": "noul"}}}])
def test_wrong_requests_are_refused(request_):
    with pytest.raises(s.RequestError):
        s.decide(request_)


def test_a_message_cannot_add_options():
    assert s.clean("card <mask> CREDIT </s> x") == "card CREDIT x"


def test_confidence():
    assert s.confidence([.5, .5]) == 0 and s.confidence([1.0, 0.0]) == 1 and s.confidence([1.0]) == 1


@needs_model
def test_all_types_in_one_request():
    a = s.decide({"state": "Короче, am uitat пин-код", "questions": {
        "team": {"type": "choice", "instructions": "Which department should get this message?", "criteria": BANK},
        "angry": {"type": "noul", "instructions": "Is the customer angry or upset?"},
        "urgent": {"type": "score", "instructions": "How soon does this need an answer?", "criteria": ["no hurry", "today", "right now"]}}})
    team, angry, urgent = (a["answers"][k] for k in ("team", "angry", "urgent"))
    assert team["choice"] == "CARD" and abs(sum(team["probabilities"].values()) - 1) < 1e-6 and list(team["probabilities"]) == list(BANK)
    assert 0 <= angry["noul"] <= 1
    assert 0 <= urgent["score"] <= 2 and urgent["legend"] == {"0": "no hurry", "1": "today", "2": "right now"}
    assert a["usage"]["output_tokens"] == 0


@needs_model
def test_options_are_read_not_remembered():
    """The same message with options that no bank has."""
    q = {"type": "choice", "instructions": "Where should this go?", "criteria": {"red room": "broken phones and computers", "blue room": "lost bank cards", "green room": "flowers"}}
    a = s.decide({"state": "Am pierdut cardul ieri în autobuz", "questions": {"room": q}})["answers"]["room"]
    assert a["choice"] == "blue room"
    q["criteria"] = {"red room": "lost bank cards", "blue room": "broken phones and computers", "green room": "flowers"}
    a = s.decide({"state": "Am pierdut cardul ieri în autobuz", "questions": {"room": q}})["answers"]["room"]
    assert a["choice"] == "red room"


@needs_model
def test_other_questions_do_not_change_an_answer():
    one = {"team": {"type": "choice", "instructions": "Which department?", "criteria": BANK}}
    more = one | {"angry": {"type": "noul", "instructions": "Is the customer angry?"}}
    a, b = (s.decide({"state": "Mi-au furat banii de pe card", "questions": q})["answers"]["team"]["probabilities"] for q in (one, more))
    assert all(abs(a[k] - b[k]) < 1e-3 for k in a)
