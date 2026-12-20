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

from backend import bankdb, banking, db, larisa_agent  # noqa: E402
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


def _operator() -> TestClient:
    op = TestClient(app)
    assert op.post("/api/operator/login", json={"pin": "2026"}).status_code == 200
    return op


def _the_request(op: TestClient, chat_id: str) -> dict:
    requests = op.get(f"/api/operator/sessions/{chat_id}").json()["requests"]
    assert len(requests) == 1
    return requests[0]


def test_deposit_waits_for_an_operator_and_the_code_is_not_saved():
    with TestClient(app):
        me = _customer(TestClient(app), "c@example.com")
        op = _operator()
        chat = Chat(me, "deposit_open")
        for text in (DO_IT, "10 000", "12 luni"):
            chat.say(text)
        turn = chat.say("Da, confirm")
        code = _code(turn)
        assert me.get("/api/customer/bank").json()["deposits"] == []  # nothing happens before the code
        assert "Cod greșit" in chat.reply("000000" if code != "000000" else "111111")
        reply = chat.reply(code)
        assert "operator" in reply and "nicio operațiune" in reply
        # the code was right, but the money is not locked: a person has not confirmed yet
        assert me.get("/api/customer/bank").json()["deposits"] == []
        request = _the_request(op, chat.id)
        assert request["status"] == "pending" and request["service"] == "deposit_open"
        assert {"label": "Sumă", "value": "10 000 MDL"} in request["rows"]
        session = me.get(f"/api/sessions/{chat.id}").json()
        assert session["status"] == "escalated" and session["pending_requests"] == 1
        assert op.post(f"/api/operator/requests/{request['id']}/approve").status_code == 200
        assert len(me.get("/api/customer/bank").json()["deposits"]) == 1
        assert me.get(f"/api/sessions/{chat.id}").json()["status"] == "active"
        last = me.get(f"/api/sessions/{chat.id}").json()["messages"][-1]
        assert last["sender"] == "operator" and "deschis" in last["raw_text"]
        con = sqlite3.connect(str(db.get_db_path()))
        saved = " ".join(r[0] for r in con.execute("SELECT raw_text FROM messages WHERE session_id = ?", (chat.id,)))
        assert code not in saved


def test_transfer_moves_money_only_after_the_operator_confirms():
    with TestClient(app):
        me = _customer(TestClient(app), "d@example.com")
        other = _customer(TestClient(app), "e@example.com")
        op = _operator()
        iban = other.get("/api/customer/bank").json()["account"]["iban"]
        chat = Chat(me, "payment")
        for text in (DO_IT, iban, "1500", larisa_agent.NO_DESCRIPTION):
            chat.say(text)
        code = _code(chat.say("Da, confirm"))
        chat.say(code)
        assert me.get("/api/customer/bank").json()["account"]["balance"] == 100000
        request = _the_request(op, chat.id)
        assert op.post(f"/api/operator/requests/{request['id']}/approve").status_code == 200
        assert me.get("/api/customer/bank").json()["account"]["balance"] == 98500
        assert other.get("/api/customer/bank").json()["account"]["balance"] == 101500
        # a request is decided once
        assert op.post(f"/api/operator/requests/{request['id']}/approve").status_code == 409
        assert op.post(f"/api/operator/requests/{request['id']}/reject", json={}).status_code == 409
        assert me.get("/api/customer/bank").json()["account"]["balance"] == 98500


def test_a_refused_request_changes_nothing_and_the_customer_is_told_why():
    with TestClient(app):
        me = _customer(TestClient(app), "r@example.com")
        op = _operator()
        chat = Chat(me, "deposit_open")
        for text in (DO_IT, "5000", "6 luni"):
            chat.say(text)
        code = _code(chat.say("Da, confirm"))
        chat.say(code)
        request = _the_request(op, chat.id)
        done = op.post(f"/api/operator/requests/{request['id']}/reject", json={"note": "datele nu se potrivesc"}).json()
        assert done["status"] == "rejected"
        assert me.get("/api/customer/bank").json()["deposits"] == []
        assert me.get("/api/customer/bank").json()["account"]["balance"] == 100000
        last = me.get(f"/api/sessions/{chat.id}").json()["messages"][-1]
        assert "nu a putut-o confirma" in last["raw_text"] and "datele nu se potrivesc" in last["raw_text"]
        assert me.get(f"/api/sessions/{chat.id}").json()["status"] == "active"


def test_credit_goes_to_an_operator_then_the_customer_accepts_the_offer():
    with TestClient(app):
        me = _customer(TestClient(app), "f@example.com")
        op = _operator()
        chat = Chat(me, "credit_open")
        for text in (DO_IT, "20000", "24", "Salariat", "15000", "0", "Auto"):
            chat.say(text)
        assert "operator" in chat.reply("Da, confirm")
        assert me.get("/api/customer/bank").json()["credits"] == []  # no application reaches the bank before the operator
        request = _the_request(op, chat.id)
        assert request["service"] == "credit_open"
        assert op.post(f"/api/operator/requests/{request['id']}/approve").status_code == 200
        assert [c["status"] for c in me.get("/api/customer/bank").json()["credits"]] == ["approved"]
        # the offer waits for the customer, who answers with the buttons
        assert db.get_agent_state(chat.id)["stage"] == "credit_offer"
        # "refuz oferta" contains the word of the accept button: it must still be a refusal
        assert "refuzat" in chat.reply("Refuz oferta")
        assert [c["status"] for c in me.get("/api/customer/bank").json()["credits"]] == ["declined"]


def test_the_customer_gets_the_decision_live_with_the_offer_buttons():
    with TestClient(app):
        me = _customer(TestClient(app), "w@example.com")
        op = _operator()
        chat = Chat(me, "credit_open")
        for text in (DO_IT, "20000", "24", "Salariat", "15000", "0", "Auto", "Da, confirm"):
            chat.say(text)
        request = _the_request(op, chat.id)
        with me.websocket_connect(f"/ws/customer/{chat.id}") as ws:
            op.post(f"/api/operator/requests/{request['id']}/approve")
            event = ws.receive_json()
        assert event["event"] == "operator_message"
        assert "Un operator a confirmat" in event["message"]["raw_text"]
        assert event["quick_replies"] == [larisa_agent.ACCEPT, larisa_agent.DECLINE]
        assert event["request"]["status"] == "approved"


def test_a_visitor_is_offered_the_two_ways_and_asked_to_sign_in_for_the_second():
    with TestClient(app):
        guest = TestClient(app)
        sid = guest.post("/api/sessions", json={}).json()["id"]
        first = guest.post(f"/api/sessions/{sid}/text", json={"text": "Vreau să deschid un card nou"}).json()
        assert first["quick_replies"] == [larisa_agent.INSTRUCTIONS, larisa_agent.DO_IT]
        assert first["login_required"] is False and "autentific" not in first["ai_message"]["raw_text"].lower()
        turn = guest.post(f"/api/sessions/{sid}/text", json={"text": larisa_agent.DO_IT}).json()
        assert "autentificat" in turn["ai_message"]["raw_text"] and turn["login_required"] is True
        assert db.get_agent_state(sid)["stage"] == "choose"  # after signing in, "Fă tu solicitarea" still works
        steps = guest.post(f"/api/sessions/{sid}/text", json={"text": larisa_agent.INSTRUCTIONS}).json()
        assert "pașii" in steps["ai_message"]["raw_text"] and steps["banking_hint"] == "card_open"
        assert db.get_agent_state(sid) is None
        assert guest.get("/api/customer/bank").status_code in (401, 403)


def test_card_bill_and_exchange_do_not_need_an_operator():
    assert larisa_agent.NEEDS_PERSON == {"credit_open", "credit_close", "deposit_open", "payment"}
    with TestClient(app):
        me = _customer(TestClient(app), "k@example.com")
        chat = Chat(me, "card_open")
        for text in (DO_IT, "Gold", "Cahul", "Da, confirm"):
            chat.say(text)
        assert _operator().get(f"/api/operator/sessions/{chat.id}").json()["requests"] == []


def test_confirming_fails_cleanly_when_the_money_is_gone():
    with TestClient(app):
        me = _customer(TestClient(app), "m@example.com")
        other = _customer(TestClient(app), "n@example.com")
        op = _operator()
        iban = other.get("/api/customer/bank").json()["account"]["iban"]
        chat = Chat(me, "payment")
        for text in (DO_IT, iban, "40000", larisa_agent.NO_DESCRIPTION):
            chat.say(text)
        chat.say(_code(chat.say("Da, confirm")))
        request = _the_request(op, chat.id)
        # while the request waits, the customer spends the money elsewhere
        bankdb.transfer(me.get("/api/customer/me").json()["id"], "Ion Rusu", iban, 70000, "")
        done = op.post(f"/api/operator/requests/{request['id']}/approve").json()
        assert done["status"] == "failed" and done["note"]
        last = me.get(f"/api/sessions/{chat.id}").json()["messages"][-1]
        assert "nu a putut-o face" in last["raw_text"]
        assert me.get("/api/customer/bank").json()["account"]["balance"] == 30000  # only the other transfer left


def test_only_an_operator_can_decide():
    with TestClient(app):
        me = _customer(TestClient(app), "o@example.com")
        op = _operator()
        chat = Chat(me, "deposit_open")
        for text in (DO_IT, "5000", "6 luni"):
            chat.say(text)
        chat.say(_code(chat.say("Da, confirm")))
        request = _the_request(op, chat.id)
        assert me.post(f"/api/operator/requests/{request['id']}/approve").status_code in (401, 403)
        assert TestClient(app).post(f"/api/operator/requests/{request['id']}/reject", json={}).status_code in (401, 403)
        assert me.get("/api/customer/bank").json()["deposits"] == []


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
