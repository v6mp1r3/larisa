"""Larisa does a bank request for the customer, in the chat. Run: python -m pytest backend/test_agent.py

Uses the simulated bank and a temporary database. The flow is started directly, so the tests do not depend on the router.
"""
import os
import re
import sqlite3
import tempfile

os.environ["DEMO_STUB_MODE"] = "1"
os.environ["DEMO_DB_PATH"] = os.path.join(tempfile.mkdtemp(), "agent.db")

from fastapi.testclient import TestClient  # noqa: E402

from backend import banking, db, larisa_agent  # noqa: E402
from backend.main import app  # noqa: E402

banking.CARD_PRODUCTION_SECONDS = 0
DO_IT = larisa_agent.DO_IT


def _customer(client: TestClient, email: str, funded: bool = True) -> TestClient:
    me = TestClient(app)
    me.post("/api/customer/register", json={"name": "Ion Rusu", "email": email, "password": "parola-lunga1"})
    if funded:
        me.post("/api/customer/profile", json={"phone": "+37360000123", "idnp": "2000000000000"})
        me.post("/api/customer/account/deposit", json={"amount": 100000})
    return me


class Chat:
    def __init__(self, me: TestClient, service: str):
        self.me = me
        self.id = me.post("/api/sessions", json={}).json()["id"]
        db.set_agent_state(self.id, larisa_agent.offer(service).state)

    def say(self, text: str) -> dict:
        return self.me.post(f"/api/sessions/{self.id}/text", json={"text": text}).json()

    def reply(self, text: str) -> str:
        return self.say(text)["ai_message"]["raw_text"]


def _code(turn: dict) -> str:
    return re.search(r"codul (\d{6})", turn["sms"]).group(1)


def test_instructions_only_gives_steps_and_button():
    with TestClient(app):
        chat = Chat(_customer(TestClient(app), "a@example.com"), "card_open")
        turn = chat.say(larisa_agent.INSTRUCTIONS)
        assert "pașii" in turn["ai_message"]["raw_text"]
        assert turn["banking_hint"] == "card_open"
        assert db.get_agent_state(chat.id) is None


def test_larisa_opens_a_card():
    with TestClient(app):
        me = _customer(TestClient(app), "b@example.com")
        chat = Chat(me, "card_open")
        for text in (DO_IT, "Gold", "Cahul", "Da, confirm"):
            chat.say(text)
        cards = me.get("/api/customer/bank").json()["cards"]
        assert [c["card_type"] for c in cards] == ["nistru_gold"]


def test_deposit_needs_the_sms_code_and_the_code_is_not_saved():
    with TestClient(app):
        me = _customer(TestClient(app), "c@example.com")
        chat = Chat(me, "deposit_open")
        for text in (DO_IT, "10 000", "12 luni"):
            chat.say(text)
        turn = chat.say("Da, confirm")
        code = _code(turn)
        assert me.get("/api/customer/bank").json()["deposits"] == []  # nothing happens before the code
        assert "Cod greșit" in chat.reply("000000" if code != "000000" else "111111")
        assert "deschis" in chat.reply(code)
        assert len(me.get("/api/customer/bank").json()["deposits"]) == 1
        con = sqlite3.connect(str(db.get_db_path()))
        saved = " ".join(r[0] for r in con.execute("SELECT raw_text FROM messages WHERE session_id = ?", (chat.id,)))
        assert code not in saved


def test_transfer_moves_money_after_the_code():
    with TestClient(app):
        me = _customer(TestClient(app), "d@example.com")
        other = _customer(TestClient(app), "e@example.com")
        iban = other.get("/api/customer/bank").json()["account"]["iban"]
        chat = Chat(me, "payment")
        for text in (DO_IT, iban, "1500", larisa_agent.NO_DESCRIPTION):
            chat.say(text)
        code = _code(chat.say("Da, confirm"))
        chat.say(code)
        assert me.get("/api/customer/bank").json()["account"]["balance"] == 98500
        assert other.get("/api/customer/bank").json()["account"]["balance"] == 101500


def test_credit_offer_can_be_refused_without_side_effects():
    with TestClient(app):
        me = _customer(TestClient(app), "f@example.com")
        chat = Chat(me, "credit_open")
        for text in (DO_IT, "20000", "24", "Salariat", "15000", "0", "Auto", "Da, confirm"):
            turn = chat.say(text)
        assert larisa_agent.ACCEPT in turn["quick_replies"]
        # "refuz oferta" contains the word of the accept button: it must still be a refusal
        assert "refuzat" in chat.reply("Refuz oferta")
        assert [c["status"] for c in me.get("/api/customer/bank").json()["credits"]] == ["declined"]


def test_cancel_and_asking_for_a_person_leave_the_flow():
    with TestClient(app):
        me = _customer(TestClient(app), "g@example.com")
        chat = Chat(me, "card_open")
        chat.say(DO_IT)
        assert "oprit" in chat.reply("anulează")
        assert db.get_agent_state(chat.id) is None
        chat = Chat(me, "card_open")
        chat.say(DO_IT)
        chat.say("Vreau un operator")
        assert db.get_agent_state(chat.id) is None
        assert me.get(f"/api/sessions/{chat.id}").json()["status"] == "escalated"


def test_a_customer_without_personal_data_is_sent_to_complete_them():
    with TestClient(app):
        chat = Chat(_customer(TestClient(app), "h@example.com", funded=False), "card_open")
        assert "IDNP" in chat.reply(DO_IT)
        assert db.get_agent_state(chat.id) is None
