import asyncio
import io
import json
import os
import tempfile
import wave
from http.cookies import SimpleCookie
from pathlib import Path
from urllib.parse import urlsplit

os.environ["DEMO_STUB_MODE"] = "1"
_TMP_DB = tempfile.NamedTemporaryFile(prefix="larisa_test_", suffix=".db", delete=False)
_TMP_DB.close()
os.environ["DEMO_DB_PATH"] = _TMP_DB.name

from backend.main import FRONTEND_DIST, app  # noqa: E402


class AsgiSession:
    """Minimal zero-dependency ASGI HTTP + WebSocket test client."""

    def __init__(self, asgi_app):
        self.app = asgi_app
        self.cookies: dict[str, str] = {}

    def _cookie_header(self) -> list[tuple[bytes, bytes]]:
        if not self.cookies:
            return []
        raw = "; ".join(f"{k}={v}" for k, v in self.cookies.items())
        return [(b"cookie", raw.encode())]

    def _save_cookies(self, headers: list[tuple[bytes, bytes]]) -> None:
        for k, v in headers:
            if k.lower() == b"set-cookie":
                c = SimpleCookie()
                c.load(v.decode())
                for morsel in c.values():
                    if morsel.value:
                        self.cookies[morsel.key] = morsel.value
                    else:
                        self.cookies.pop(morsel.key, None)

    async def request(
        self,
        method: str,
        path: str,
        *,
        json_body: dict | None = None,
        raw_body: bytes = b"",
        content_type: str | None = None,
    ) -> tuple[int, bytes, dict[str, str]]:
        if json_body is not None:
            raw_body = json.dumps(json_body).encode("utf-8")
            content_type = "application/json"

        parts = urlsplit(path)
        headers: list[tuple[bytes, bytes]] = [(b"host", b"127.0.0.1:8000"), *self._cookie_header()]
        if content_type:
            headers.append((b"content-type", content_type.encode()))
        if raw_body:
            headers.append((b"content-length", str(len(raw_body)).encode()))

        scope = {
            "type": "http",
            "asgi": {"version": "3.0"},
            "http_version": "1.1",
            "method": method.upper(),
            "scheme": "http",
            "path": parts.path,
            "query_string": parts.query.encode(),
            "headers": headers,
            "client": ("127.0.0.1", 50000),
            "server": ("127.0.0.1", 8000),
        }

        sent = False
        status_code = 500
        resp_headers: list[tuple[bytes, bytes]] = []
        chunks: list[bytes] = []

        async def receive():
            nonlocal sent
            if not sent:
                sent = True
                return {"type": "http.request", "body": raw_body, "more_body": False}
            await asyncio.Future()

        async def send(msg):
            nonlocal status_code, resp_headers
            if msg["type"] == "http.response.start":
                status_code = msg["status"]
                resp_headers = msg.get("headers", [])
            elif msg["type"] == "http.response.body":
                chunks.append(msg.get("body", b""))

        await self.app(scope, receive, send)
        self._save_cookies(resp_headers)
        hdr_map = {k.decode().lower(): v.decode() for k, v in resp_headers}
        return status_code, b"".join(chunks), hdr_map


def _make_wav_bytes(duration_s: float = 0.5, sr: int = 16000) -> bytes:
    buf = io.BytesIO()
    with wave.open(buf, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sr)
        wf.writeframes(b"\x10\x00" * int(sr * duration_s))
    return buf.getvalue()


def _multipart_audio(filename: str, data: bytes, mime: str) -> tuple[bytes, str]:
    boundary = "----LarisaTestBoundary7MA4YWxk"
    body = (
        f"--{boundary}\r\n"
        f'Content-Disposition: form-data; name="audio"; filename="{filename}"\r\n'
        f"Content-Type: {mime}\r\n\r\n"
    ).encode() + data + f"\r\n--{boundary}--\r\n".encode()
    return body, f"multipart/form-data; boundary={boundary}"


async def _run_checks() -> None:
    async with app.router.lifespan_context(app):
        cust = AsgiSession(app)

        # 1. Health + static SPA routes + CSP check
        st, body, hdrs = await cust.request("GET", "/api/health")
        assert st == 200, body
        assert json.loads(body)["status"] == "ok"
        assert "ws://127.0.0.1:*" in hdrs["content-security-policy"]

        if (FRONTEND_DIST / "index.html").exists():
            for route in ("/", "/operator"):
                st, html_bytes, _ = await cust.request("GET", route)
                html = html_bytes.decode()
                assert st == 200, f"{route} -> {st}"
                assert '<div id="root"></div>' in html

        # 2. Create customer session + test all demo & product phrases + live structured summary
        st, body, _ = await cust.request("POST", "/api/sessions", json_body={})
        assert st == 201, body
        created = json.loads(body)
        session_id = created["id"]
        assert created["conversation_summary"] is not None
        assert created["conversation_summary"]["turn_count"] == 0

        cases = [
            ("Vreau să blochez cardul, l-am pierdut la piață", "CARD", "auto", None),
            ("Îmi trebuie un credit fără spravcă de salariu", "CREDIT", "auto", "справка"),
            ("Cum scot nalicica fără procente?", "CARD", "auto", "наличка"),
            ("Ce dobândă am la Depozit Tezaur?", "ACCOUNT", "auto", None),
            ("Cât costă un transfer între conturi?", "TRANSFER", "auto", None),
            ("Care e cursul euro azi?", "ACCOUNT", "auto", None),
        ]
        for idx, (phrase, dept, action, norm_word) in enumerate(cases, start=1):
            st, body, _ = await cust.request(
                "POST", f"/api/sessions/{session_id}/text", json_body={"text": phrase}
            )
            assert st == 200, body
            turn = json.loads(body)
            cm = turn["customer_message"]
            assert cm["department"] == dept, f"{phrase}: expected {dept}, got {cm['department']}"
            assert cm["action"] == action, f"{phrase}: expected {action}, got {cm['action']}"
            if norm_word:
                assert norm_word in cm["normalized_text"], cm["normalized_text"]
            assert turn["ai_message"] is not None
            summary = turn["session"]["conversation_summary"]
            assert summary is not None
            assert summary["turn_count"] == idx
            assert summary["headline"]
            assert summary["recommended_action"]

        # 3. Voice upload via ffmpeg + transcript correction -> FRAUD escalation + live summary update
        mp_body, mp_ct = _multipart_audio("speech.wav", _make_wav_bytes(), "audio/wav")
        st, body, _ = await cust.request(
            "POST", f"/api/sessions/{session_id}/voice", raw_body=mp_body, content_type=mp_ct
        )
        assert st == 200, body
        voice_msg_id = json.loads(body)["customer_message"]["id"]

        st, body, _ = await cust.request(
            "PATCH",
            f"/api/messages/{voice_msg_id}/transcript",
            json_body={"edited_text": "M-a sunat cineva și mi-a cerut код din SMS"},
        )
        assert st == 200, body
        edited = json.loads(body)
        assert edited["customer_message"]["department"] == "FRAUD"
        assert edited["session"]["fraud_flag"] is True
        assert edited["session"]["status"] == "escalated"
        assert edited["ai_message"] is not None
        fraud_summary = edited["session"]["conversation_summary"]
        assert fraud_summary is not None
        assert fraud_summary["risk_level"] == "high"
        assert fraud_summary["department"] == "FRAUD"
        assert len(fraud_summary["key_points"]) >= 1
        assert len(fraud_summary["topics_discussed"]) >= 2

        # 4. Operator login + live WebSocket push to customer on takeover, reply, release, resolve
        op = AsgiSession(app)
        st, body, _ = await op.request("POST", "/api/operator/login", json_body={"pin": "2026"})
        assert st == 200, body

        st, body, _ = await op.request("GET", "/api/operator/sessions")
        assert st == 200, body
        op_sessions = json.loads(body)
        assert len(op_sessions) >= 4
        assert all(s.get("conversation_summary") is not None for s in op_sessions)

        in_q: asyncio.Queue = asyncio.Queue()
        out_q: asyncio.Queue = asyncio.Queue()
        ws_scope = {
            "type": "websocket",
            "asgi": {"version": "3.0"},
            "scheme": "ws",
            "path": f"/ws/customer/{session_id}",
            "query_string": b"",
            "headers": [(b"host", b"127.0.0.1:8000"), *cust._cookie_header()],
            "client": ("127.0.0.1", 50001),
            "server": ("127.0.0.1", 8000),
        }
        await in_q.put({"type": "websocket.connect"})
        ws_task = asyncio.create_task(app(ws_scope, in_q.get, out_q.put))
        accepted = await asyncio.wait_for(out_q.get(), timeout=3)
        assert accepted["type"] == "websocket.accept"

        st, _, _ = await op.request("POST", f"/api/operator/sessions/{session_id}/takeover")
        assert st == 200
        ev1 = json.loads((await asyncio.wait_for(out_q.get(), timeout=3))["text"])
        assert ev1["event"] == "operator_joined"

        st, _, _ = await op.request(
            "POST",
            f"/api/operator/sessions/{session_id}/reply",
            json_body={"text": "Bună ziua, am blocat cardul și verificăm tranzacțiile."},
        )
        assert st == 200
        ev2 = json.loads((await asyncio.wait_for(out_q.get(), timeout=3))["text"])
        assert ev2["event"] == "operator_message"
        assert "blocat cardul" in ev2["message"]["raw_text"]

        st, _, _ = await op.request("POST", f"/api/operator/sessions/{session_id}/release")
        assert st == 200
        ev3 = json.loads((await asyncio.wait_for(out_q.get(), timeout=3))["text"])
        assert ev3["event"] == "operator_left"

        # 5. Corporate email login + resolve session endpoint + session_resolved WS event
        op_corp = AsgiSession(app)
        st, body, _ = await op_corp.request(
            "POST",
            "/api/operator/login",
            json_body={"email": "elena.rusu@nistrubanca.md", "password": "demo-password"},
        )
        assert st == 200, body
        st, body, _ = await op_corp.request("POST", f"/api/operator/sessions/{session_id}/resolve")
        assert st == 200, body
        assert json.loads(body)["status"] == "resolved"
        ev4 = json.loads((await asyncio.wait_for(out_q.get(), timeout=3))["text"])
        assert ev4["event"] == "session_resolved"

        await in_q.put({"type": "websocket.disconnect", "code": 1000})
        await asyncio.wait_for(ws_task, timeout=3)

        # 6. Resolved session rejects new customer turns (409) & new session on same device stays isolated
        st, body, _ = await cust.request(
            "POST",
            f"/api/sessions/{session_id}/text",
            json_body={"text": "O întrebare nouă după rezolvare"},
        )
        assert st == 409, f"Expected 409 for resolved session, got {st}: {body}"

        st, body, _ = await cust.request("POST", "/api/sessions", json_body={})
        assert st == 201, body
        session_id_2 = json.loads(body)["id"]
        assert session_id_2 != session_id

        st, body, _ = await cust.request(
            "POST",
            f"/api/sessions/{session_id_2}/text",
            json_body={"text": "Care e cursul euro azi?"},
        )
        assert st == 200, body
        turn2 = json.loads(body)
        assert turn2["session"]["id"] == session_id_2
        assert turn2["session"]["conversation_summary"]["turn_count"] == 1

        # Both sessions remain readable from the same device cookie, and messages did not leak across them
        st, body1, _ = await cust.request("GET", f"/api/sessions/{session_id}")
        assert st == 200, body1
        st, body2, _ = await cust.request("GET", f"/api/sessions/{session_id_2}")
        assert st == 200, body2
        msgs1 = json.loads(body1)["messages"]
        msgs2 = json.loads(body2)["messages"]
        assert not any("O întrebare nouă după rezolvare" in m["raw_text"] for m in msgs1)
        assert len([m for m in msgs2 if m["sender"] == "customer"]) == 1


def main() -> None:
    try:
        asyncio.run(_run_checks())
    finally:
        for suffix in ("", "-wal", "-shm"):
            p = Path(f"{_TMP_DB.name}{suffix}")
            if p.exists():
                p.unlink()
    print("All integration checks passed.")


if __name__ == "__main__":
    main()
