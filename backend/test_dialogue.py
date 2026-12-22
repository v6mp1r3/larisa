"""Larisa asks before she calls a person, remembers what was said, and closes solved conversations.

    .venv/bin/python -W ignore -m pytest -q backend/test_dialogue.py
"""
import asyncio

import pytest

from backend import dialogue as d
from backend.resume import SOLVED_REPLY
from router import own
from router.route import which_model

needs_model = pytest.mark.skipif(bool(own.problem()), reason="our decision model is not on this computer")


@pytest.mark.parametrize("text", [
    "bine, mersi, am reusit sa scot", "Am reușit!", "s-a rezolvat", "Mersi, problema s-a rezolvat", "nu, mersi", "gata, merge acum", "Nu mai am nevoie, mersi",
    "спасибо, получилось", "Всё работает, спасибо", "Super, am rezolvat", "S-a rezolvat, mersi", "asta e tot, mulțumesc", "poluchilos, spasibo", "thanks, it works"])
def test_solved(text):
    assert d.is_solved(text)


@pytest.mark.parametrize("text", [
    "nu am reusit sa scot", "n-am reușit", "nam reusit", "nu s-a rezolvat", "încă nu merge", "не получилось", "am reușit să intru, dar nu văd banii", "cum fac dacă nu s-a rezolvat?",
    "am reusit sa trimit banii gresit", "mersi, dar mai am o întrebare", "Am pierdut cardul", "mersi", "s-a rezolvat?", "nu merge nimic", "Vreau să închid cardul"])
def test_not_solved(text):
    assert not d.is_solved(text)


def test_thanks_greetings_and_topics():
    assert d.is_thanks("Mersi mult!") and d.is_thanks("спасибо большое") and not d.is_thanks("mersi, am pierdut cardul") and not d.is_thanks("bine")
    assert d.is_greeting("Bună ziua!") and d.is_greeting("Alo, Larisa") and not d.is_greeting("Bună ziua, am pierdut cardul")
    for text, topic in [("Card", "CARD"), ("e vorba despre un credit", "CREDIT"), ("Transfer sau plată", "TRANSFER"), ("про карту", "CARD"), ("Altceva", "OTHER"),
                        ("cont", "ACCOUNT"), ("Aplicația", "APP"), ("am pierdut cardul", None), ("cardul nu mai lucrează", None), ("bani", None)]:
        assert d.topic_only(text) == topic, text


@pytest.fixture
def talk(monkeypatch):
    """talk(messages) -> steps, with the real cleaner and decision model and the backend's own logic."""
    from backend import main
    from backend.adapters import _apply_extra_cyrillic_variants
    from cleanup.normalize import normalize
    from router.route import route

    monkeypatch.setattr(main.adapters, "normalize", lambda t: _apply_extra_cyrillic_variants(normalize(t)))
    monkeypatch.setattr(main.adapters, "route", lambda t, also="": route(t))

    def run(*messages):
        history, session, steps = [], {"status": "active", "fraud_flag": False, "department": None}, []
        for text in messages:
            r = asyncio.run(main._decide(session, text, history))
            step = r["step"]
            history += [{"sender": "customer", "raw_text": text, "action": step.action}, {"sender": "ai_agent", "raw_text": step.reply}]
            session["fraud_flag"] = session["fraud_flag"] or r["fraud"]
            if step.kind in ("person", "fraud"):
                session["status"] = "escalated"
            steps.append((step.kind, r["route"]["department"], step))
        return steps

    return run


@needs_model
def test_unclear_request_gets_a_question_and_the_answer_is_understood(talk):
    first, second = talk("Am o întrebare despre bani", "nu mi-au venit")
    assert first[0] == "ask" and first[2].buttons
    assert second[:2] == ("answer", "TRANSFER")


@needs_model
def test_the_topic_button_leads_to_the_next_question(talk):
    first, second, third = talk("Am o întrebare", "Card", "Am uitat PIN-ul de la card")
    assert first[0] == "ask" and second[0] == "ask" and "card" in second[2].reply and third[:2] == ("answer", "CARD")


@needs_model
def test_every_button_is_understood(talk):
    for department, (button, _, question, options) in d.TOPICS.items():
        for option in options:
            steps = talk("Am o întrebare", button, option)
            assert steps[1][2].reply == question
            assert steps[2][1] == department and steps[2][0] in ("answer", "ask"), (option, steps[2])


@needs_model
def test_no_quotes_about_something_else(talk):
    """These once got paragraphs about the CVV code, about fines and about loans."""
    for text, part in [("nu imi vine codul sms", "cere codul din nou"), ("am uitat parola", "Am uitat parola"), ("Banii trimiși nu au ajuns", "Istoric"),
                       ("Cardul nu trece la magazin", "PIN"), ("Aplicația arată eroare", "repornește")]:
        kind, _, step = talk(text)[0]
        assert kind in ("answer", "ask") and "CVV" not in step.reply, (text, step.reply)
        if which_model() == "own":  # the Jev-style model is less sure, so Larisa may ask first
            assert part in step.reply, (text, step.reply)
    kind, _, step = talk("am o problema cu cardu")[0]
    assert kind == "ask" and step.reply == d.TOPICS["CARD"][2]


@needs_model
def test_a_person_comes_after_two_unclear_answers(talk):
    if which_model() == "jev":  # it understands a bare "help" as a wish for a person, so she calls one at once
        assert talk("Ajutor")[0][0] == "person"
        return
    steps = talk("Ajutor", "nu știu", "hmm")
    assert [s[0] for s in steps] == ["ask", "ask", "person"]
    assert [s[0] for s in talk("Am o întrebare", "nu știu exact", "ceva")] == ["ask", "ask", "person"]
    assert talk("Bună ziua", "Care e vremea mâine?")[1][0] == "answer"  # politely: not about the bank


@needs_model
def test_a_person_comes_at_once_when_asked(talk):
    assert talk("Vreau un operator")[0][0] == "person" and talk("Соедините меня с человеком")[0][0] == "person"


def test_words_that_ask_for_a_person():
    for text in ("Vreau un operator", "operator", "оператор", "Pot să vorbesc cu un om viu?", "хочу поговорить с человеком", "conectați-mă cu un operator vă rog", "vreau sa vorbesc cu cineva"):
        assert d.wants_person(text), text
    for text in ("nu vreau operator", "Am pierdut cardul", "am schimbat operatorul de telefonie mobila", "nu merge operatorul"):
        assert not d.wants_person(text), text


@needs_model
@pytest.mark.parametrize("ask", ["Vreau un operator", "operator", "хочу оператора", "vreau sa vorbesc cu un om", "Соедините меня с человеком"])
@pytest.mark.parametrize("before", [
    ["Am o întrebare despre bani", "Transfer sau plată", "Banii trimiși nu au ajuns"],  # after an answer
    ["Am o întrebare despre bani"], ["Am o întrebare", "Card"], ["Bună ziua"],  # after a question
    ["Cum scot nalișca fără procente?"]])  # after "Te-am ajutat?"
def test_a_person_comes_at_once_in_the_middle_of_a_chat(talk, before, ask):
    *_, (kind, _, step) = talk(*before, ask)
    assert kind == "person" and step.reply == d.COMING and not step.buttons
    assert talk(*before, ask, ask)[-1][2].reply == d.WAITING


@needs_model
def test_never_the_same_answer_twice_in_a_row(talk):
    for chat in (["Banii trimiși nu au ajuns", "tot nu au ajuns banii"], ["nu imi vine codul sms", "tot nu vine codul"], ["Cardul nu mai lucrează", "am incercat, tot nu merge cardul"]):
        first, second = talk(*chat)
        assert second[2].reply != first[2].reply
        if which_model() == "jev" and first[0] == "ask":  # less sure: it may still be asking
            continue
        assert first[0] in ("answer", "ask") and len(first[2].reply) > 80 and second[0] == "person" and second[2].reply == d.NOT_HELPED, (chat, second)


@needs_model
def test_cards_in_transnistria(talk):
    for text in ("Pot folosi cardul în Transnistria?", "cardul lucreaza in Tiraspol?", "Карта работает в Приднестровье?"):
        kind, _, step = talk(text)[0]
        assert kind in ("answer", "ask") and "regiunea transnistreană" in step.reply, (text, step)


@needs_model
def test_fraud_is_never_a_question(talk):
    for text in ("M-a sunat cineva de la bancă și mi-a cerut codul din SMS", "Cineva m-a apelat de la bancă și mi-a zis că cardul e stricat și să-i dau cifrele"):
        assert talk(text)[0][0] == "fraud"
        assert talk("Am o întrebare", text)[1][0] == "fraud"
        assert talk(text, "mersi, s-a rezolvat")[1][0] == "thanks"  # a person still checks it


@needs_model
def test_solved_closes_the_conversation(talk):
    steps = talk("Cum scot nalișca fără procente?", "bine, mersi, am reusit sa scot")
    assert steps[0][0] in ("answer", "ask") and steps[1][0] == "solved" and steps[1][2].reply == SOLVED_REPLY and steps[1][2].action is None
    assert talk("Am pierdut cardul", "mersi", "nu")[-1][0] == "solved"
    assert talk("bine, mersi, am reusit sa scot")[0][0] != "solved"  # nothing was discussed yet
