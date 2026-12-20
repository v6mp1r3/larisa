"""Run with: .venv/bin/python -m pytest router -q"""
import socket

import pytest

from router.common import DEPARTMENTS, load_recording_texts
from router import own, system_one
from router.route import route, which_model


@pytest.fixture(autouse=True)
def no_network(monkeypatch):
    def blocked(*args, **kwargs):
        raise AssertionError("the router tried to use the network")

    monkeypatch.setattr(socket.socket, "connect", blocked)


def test_output_matches_the_agreed_format():
    r = route("Mi s-a blocat карточка.")
    assert set(r) == {"department", "probability", "all", "action"}
    assert set(r["all"]) == set(DEPARTMENTS)
    assert r["department"] in DEPARTMENTS and r["action"] in ("auto", "human")
    assert abs(sum(r["all"].values()) - 1) < 1e-6


def test_silence_goes_to_a_human():
    assert route("  ")["action"] == "human"


def test_human_requests_are_never_automatic():
    assert route("Nu vreau să vorbesc cu робот, соедините меня cu un om.")["action"] == "human"


def test_recording_file_is_read_completely():
    rows = load_recording_texts()
    assert len(rows) == 115 and {d for _, d, _ in rows} == set(DEPARTMENTS)


def test_two_transcripts_of_one_recording():
    r = route("bună ziua, mi s-a blocat cartea, ci caș nu pot să plătesc la magazin.",
              "Bânăze mi s-a blocat cartaci ca și nu pot să plătesc la magazin.")
    assert r["department"] == "CARD"


def test_one_silent_model_does_not_break_routing():
    assert route("", "Mi s-a blocat карточка") == route("Mi s-a blocat карточка")


@pytest.fixture
def choose(monkeypatch):
    def use(name):
        monkeypatch.setenv("DECISION_MODEL", name)
        which_model.cache_clear()
    yield use
    which_model.cache_clear()


@pytest.mark.parametrize("name, missing", [("jev", not system_one.FILE.exists()), ("own", bool(own.problem()))])
def test_the_chosen_model_is_used(choose, name, missing):
    if missing:
        pytest.skip("its file is not on this computer")
    choose(name)
    assert which_model() == name
    assert route("Mi s-a blocat карточка.")["department"] == "CARD"


def test_an_unknown_model_is_refused(choose):
    choose("gpt")
    with pytest.raises(ValueError):
        which_model()


def test_the_first_router_takes_over_if_the_models_are_missing(choose, monkeypatch):
    for m in (own, system_one):
        monkeypatch.setattr(m, "FILE", m.FILE.with_name("missing.safetensors"))
    choose("jev")
    with pytest.warns(UserWarning, match="missing"):
        assert which_model() == "backup"
    assert route("Mi s-a blocat карточка.")["department"] == "CARD"
