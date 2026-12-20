import hashlib
import hmac
import os
import secrets
import time
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import (
    Cookie,
    FastAPI,
    File,
    Form,
    HTTPException,
    Query,
    Request,
    Response,
    UploadFile,
    WebSocket,
    WebSocketDisconnect,
    status,
)
from fastapi.concurrency import run_in_threadpool
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from backend import db, larisa_agent
from backend.adapters import adapters
from backend.audio import AudioConversionError, convert_to_16k_mono_wav, safe_unlink
from backend.knowledge_retriever import retriever
from backend.resume import (
    AUTO_THRESHOLD,
    apply_safety_rules,
    build_department_reply,
    build_english_voice_reply,
    illegal_safety_reply,
    mask_card_numbers,
    privacy_safety_reply,
    violence_safety_reply,
)
from backend.schemas import (
    AuditEventOut,
    ChatListItemOut,
    CreateSessionRequest,
    HealthOut,
    MessageOut,
    CustomerLoginRequest,
    CustomerOut,
    CustomerRegisterRequest,
    OperatorLoginRequest,
    OperatorReplyRequest,
    RequestDecision,
    RequestOut,
    SessionDetailOut,
    SessionOut,
    TextMessageRequest,
    TranscriptEditRequest,
    TtsRequest,
    TurnResponse,
)
from backend import bankdb, banking, dialogue
from backend.accounts import LOGIN_REQUIRED_REPLY, hash_password, needs_account, verify_password
from backend.bank_routes import make_router
from backend.tts import is_tts_available, list_available_voices, synthesize_romanian_wav, warm_up_tts
from backend.ws import ws_manager



def _load_secret_key() -> str:
    """The signing key survives restarts, so people stay signed in. DEMO_SECRET_KEY overrides it."""
    env = os.getenv("DEMO_SECRET_KEY")
    if env:
        return env
    key_file = Path(__file__).resolve().parent / "data" / "secret.key"  # backend/data/ is not in git
    try:
        return key_file.read_text().strip()
    except FileNotFoundError:
        key = secrets.token_hex(32)
        key_file.parent.mkdir(parents=True, exist_ok=True)
        key_file.write_text(key)
        key_file.chmod(0o600)
        return key


SECRET_KEY = _load_secret_key()
ACCOUNT_COOKIE_DAYS = 7
OPERATOR_PIN = os.getenv("OPERATOR_PIN", "2026")
CUSTOMER_COOKIE = "bank_customer_session"
OPERATOR_COOKIE = "bank_operator_auth"
ACCOUNT_COOKIE = "bank_customer_account"
MAX_COOKIE_SESSIONS = 10

FRONTEND_DIST = Path(__file__).resolve().parents[1] / "frontend" / "dist"


def _sign_value(value: str) -> str:
    sig = hmac.new(SECRET_KEY.encode("utf-8"), value.encode("utf-8"), hashlib.sha256).hexdigest()
    return f"{value}.{sig}"


def _verify_signed_value(token: str | None) -> str | None:
    if not token or "." not in token:
        return None
    value, sig = token.rsplit(".", 1)
    expected = hmac.new(SECRET_KEY.encode("utf-8"), value.encode("utf-8"), hashlib.sha256).hexdigest()
    if hmac.compare_digest(sig, expected):
        return value
    return None


def _extract_customer_sessions(customer_token: str | None) -> list[str]:
    """Extracts up to MAX_COOKIE_SESSIONS authorized session IDs for this browser."""
    verified = _verify_signed_value(customer_token)
    if not verified:
        return []
    return [sid for sid in verified.split(",") if sid]


def _append_customer_session_cookie(existing_token: str | None, new_session_id: str) -> str:
    existing = [sid for sid in _extract_customer_sessions(existing_token) if sid != new_session_id]
    existing.append(new_session_id)
    trimmed = existing[-MAX_COOKIE_SESSIONS:]
    return _sign_value(",".join(trimmed))


def _require_operator(operator_token: str | None) -> None:
    if _verify_signed_value(operator_token) != "operator":
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Operator authentication required.",
        )


def _require_customer_or_operator(
    session_id: str,
    customer_token: str | None,
    operator_token: str | None,
) -> None:
    if _verify_signed_value(operator_token) == "operator":
        return
    if session_id in _extract_customer_sessions(customer_token):
        return
    raise HTTPException(
        status_code=status.HTTP_403_FORBIDDEN,
        detail="Access denied for this session.",
    )


BANKING_HINT_REPLIES = {
    "card_open": "Poți cere cardul chiar acum. Apasă butonul.",
    "credit_open": "Poți cere creditul chiar acum. Apasă butonul.",
    "credit_close": "Poți închide creditul chiar acum. Apasă butonul.",
    "deposit_open": "Poți deschide depozitul chiar acum. Apasă butonul.",
    "payment": "Poți trimite banii chiar acum. Apasă butonul.",
    "bill": "Poți plăti factura chiar acum. Apasă butonul.",
    "exchange": "Poți schimba valuta chiar acum. Apasă butonul.",
}


def _current_customer(account_token: str | None) -> dict | None:
    value = _verify_signed_value(account_token)
    if not value or not value.startswith("acct:"):
        return None
    return db.get_customer(value[5:])


def _set_account_cookie(response: Response, customer_id: str) -> None:
    response.set_cookie(
        key=ACCOUNT_COOKIE,
        value=_sign_value(f"acct:{customer_id}"),
        httponly=True,
        samesite="lax",
        max_age=ACCOUNT_COOKIE_DAYS * 24 * 3600,
    )


def _score_example(text: str) -> dict:
    """What the real pipeline answers for an example message, in the shape db.py seeds."""
    t0 = time.perf_counter()
    normalized = adapters.normalize(text)
    result, fraud_flag = apply_safety_rules(adapters.route(normalized))
    return {
        "normalized": normalized,
        "dept": result["department"],
        "prob": result["probability"],
        "all": result["all"],
        "action": result["action"],
        "status": "escalated" if result["action"] == "human" else "active",
        "fraud_flag": fraud_flag,
        "reply": build_department_reply(
            result["department"],
            result["action"],
            fraud_flag,
            raw_text=text,
            normalized_text=normalized,
        ),
        "route_ms": int((time.perf_counter() - t0) * 1000),
    }


@asynccontextmanager
async def lifespan(_app: FastAPI):
    db.init_db()
    db.backfill_topics()
    db.rebuild_summaries()
    bankdb.init_bank_tables()
    await run_in_threadpool(adapters.warm_up)
    await run_in_threadpool(warm_up_tts)
    await run_in_threadpool(db.seed_demo_sessions, None if db.is_stub_mode() else _score_example)
    yield


app = FastAPI(
    title="Moldovan Sovereign Bank Router API",
    version="0.1.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://127.0.0.1:5173",
        "http://localhost:5173",
        "http://127.0.0.1:8000",
        "http://localhost:8000",
    ],
    allow_credentials=True,
    allow_methods=["GET", "POST", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=["Content-Type"],
)


@app.middleware("http")
async def security_headers_middleware(request: Request, call_next):
    response = await call_next(request)
    response.headers["Content-Security-Policy"] = (
        "default-src 'self'; "
        "connect-src 'self' http://127.0.0.1:* http://localhost:* ws://127.0.0.1:* ws://localhost:*; "
        "media-src 'self' blob:; "
        "style-src 'self' 'unsafe-inline' https://fonts.googleapis.com; "
        "font-src 'self' https://fonts.gstatic.com; "
        "img-src 'self' data: blob:"
    )
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "no-referrer"
    return response


async def _agent_turn(session: dict, safe_text: str, customer: dict | None) -> dict | None:
    """A message that answers Larisa's question while she does a request for the customer. None: not part of it.

    A visitor who is not signed in can only answer the first question (instructions, or Larisa does it).
    """
    state = db.get_agent_state(session["id"])
    if not state:
        return None
    # Someone who asks for a person, or whose message raises an alarm, leaves the flow at once.
    if dialogue.wants_person(safe_text):
        return {"leave": True}
    route_result, fraud_flag = apply_safety_rules(await run_in_threadpool(adapters.route, adapters.normalize(safe_text)))
    if fraud_flag:
        return {"leave": True}
    if customer is None:
        turn = larisa_agent.advance_guest(state, safe_text)
    else:
        turn = await run_in_threadpool(larisa_agent.advance, state, safe_text, customer["id"], customer["name"])
    if turn is None:
        return {"leave": True}
    dept = larisa_agent.SERVICE_DEPARTMENT.get(state["service"], "ACCOUNT")
    return {
        "normalized": "••••••" if turn.hide_input else adapters.normalize(safe_text),
        "stored_text": "••••••" if turn.hide_input else None,
        "route": {"department": dept, "probability": 0.0, "action": "auto", "all": {}},
        "fraud": False,
        "route_ms": 0,
        "step": dialogue.Step("answer", turn.reply, "auto", turn.buttons),
        "scored": False,  # the answer belongs to the request in progress, so it adds no new department
        "topic": None,
        "login_required": turn.login_required,
        "hint": turn.hint,
        "spoken_en": None,
        "agent": turn.state,
        "sms": turn.sms,
        "request": turn.request,
    }


async def _decide(
    session: dict,
    safe_text: str,
    history: list[dict],
    also_text: str = "",
    signed_in: bool = False,
    customer: dict | None = None,
) -> dict:
    """The model's judgement of one message, and what Larisa does next. history: the messages before this one.

    customer: the signed-in customer. Only then can Larisa do a bank request for them.
    """
    left_flow = False
    if customer is not None:
        signed_in = True
    if session.get("id") and db.get_agent_state(session["id"]):
        turn = await _agent_turn(session, safe_text, customer)
        if turn and not turn.get("leave"):
            return turn
        left_flow = True  # the flow ended, or the customer signed out in the middle of a request
    result = await _route_message(session, safe_text, history, also_text, signed_in, customer)
    if left_flow:
        result["agent"] = None
    return result


async def _route_message(
    session: dict,
    safe_text: str,
    history: list[dict],
    also_text: str,
    signed_in: bool,
    customer: dict | None,
) -> dict:
    t0 = time.perf_counter()
    normalized = full = adapters.normalize(safe_text)
    route_result, fraud_flag = apply_safety_rules(await run_in_threadpool(adapters.route, normalized, also_text))
    before = dialogue.context(safe_text, history)
    asks_person = route_result["department"] == "HUMAN" and route_result["probability"] >= AUTO_THRESHOLD
    if before and route_result["action"] != "auto" and not (fraud_flag or asks_person):  # unclear alone: read it together with what was said before
        full = adapters.normalize(f"{before}. {safe_text}")
        route_result, fraud_flag = apply_safety_rules(await run_in_threadpool(adapters.route, full))
    route_ms = int((time.perf_counter() - t0) * 1000)

    step = dialogue.next_step(
        safe_text,
        full,
        route_result,
        fraud_flag,
        history,
        joined=full != normalized,
        waiting=session["status"] == "escalated",
        fraud_before=bool(session["fraud_flag"]),
    )
    words = f"{safe_text} {full}"
    is_safety_block = bool(
        violence_safety_reply(words, fraud_flag=fraud_flag)
        or illegal_safety_reply(words)
        or privacy_safety_reply(words)
    )
    clear_request = (
        not is_safety_block
        and route_result["action"] == "auto"
        and step.kind in ("answer", "ask")
        and not dialogue.topic_only(safe_text)
    )
    login_required = clear_request and not signed_in and needs_account(route_result["department"], "auto", False, words)
    hint = banking.banking_hint(route_result["department"], words) if clear_request else None
    agent_state: dict | None | str = "keep"
    if hint and session.get("control_mode", "ai") == "ai":
        # Larisa offers two ways: instructions only, or she does the request herself (a visitor is asked to sign in for that).
        offer = larisa_agent.offer(hint)
        step = dialogue.Step("answer", offer.reply, "auto", offer.buttons)
        # The sign-in is mentioned only if the visitor picks "do it": not here, so no sign-in button yet.
        agent_state, hint, login_required = offer.state, None, False
    elif login_required or hint:
        reply = LOGIN_REQUIRED_REPLY if login_required else BANKING_HINT_REPLIES[hint]
        step = dialogue.Step("answer", reply, "auto")
    spoken_en = None
    if step.kind in ("answer", "fraud"):
        spoken_en = build_english_voice_reply(
            route_result["department"], step.action, fraud_flag, raw_text=safe_text, normalized_text=full
        )
    return {
        "normalized": normalized,
        "route": route_result,
        "fraud": fraud_flag,
        "route_ms": route_ms,
        "step": step,
        "scored": step.action is not None,  # "thanks" is not a request, so it gets no department
        # asking for a person does not change the subject: the operator still sees that it is about a transfer
        "topic": None if step.kind == "person" and session["department"] in dialogue.TOPICS else route_result["department"],
        "login_required": login_required,
        "hint": hint,
        "spoken_en": spoken_en,
        **({} if agent_state == "keep" else {"agent": agent_state}),
    }


async def _process_customer_turn(
    session: dict,
    *,
    input_type: str,
    raw_text: str,
    also_text: str = "",
    stt_ms: int | None = None,
    customer: dict | None = None,
) -> TurnResponse:
    if session["status"] == "resolved":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Session is already resolved. Start a new session.",
        )

    safe_raw = mask_card_numbers(raw_text)

    if session["control_mode"] == "human":
        customer_msg = db.add_message(
            session_id=session["id"],
            sender="customer",
            input_type=input_type,
            raw_text=safe_raw,
            normalized_text=adapters.normalize(safe_raw),
            stt_ms=stt_ms,
        )
        updated_session = db.update_session_state(session["id"])
        assert updated_session is not None
        await ws_manager.broadcast_operator(
            {
                "event": "message_added",
                "session": updated_session,
                "message": customer_msg,
            }
        )
        return TurnResponse(
            customer_message=MessageOut(**customer_msg),
            ai_message=None,
            session=SessionOut(**updated_session),
        )

    d = await _decide(session, safe_raw, db.get_messages(session["id"]), also_text, customer=customer)
    step, route_result, fraud_flag, scored = d["step"], d["route"], d["fraud"], d["scored"]
    if "agent" in d:
        db.set_agent_state(session["id"], d["agent"])

    customer_msg = db.add_message(
        session_id=session["id"],
        sender="customer",
        input_type=input_type,
        raw_text=d.get("stored_text") or safe_raw,
        normalized_text=d["normalized"],
        department=route_result["department"] if scored else None,
        probability=route_result["probability"] if scored else None,
        all_scores=route_result["all"] if scored else None,
        action=step.action,
        stt_ms=stt_ms,
        route_ms=d["route_ms"],
    )
    ai_msg = db.add_message(
        session_id=session["id"],
        sender="ai_agent",
        input_type="text",
        raw_text=step.reply,
        department=route_result["department"] if scored else None,
    )

    # A prepared request waits for a person to confirm it. It is saved before the session state, so the chat shows it at once.
    prepared = d.get("request")
    request = None
    if prepared and customer:
        request = db.create_request(
            session["id"], customer, prepared["service"], prepared["title"], prepared["rows"], prepared["data"]
        )

    # Once a person is needed, the session waits for a person, unless the customer says that it is solved.
    needs_human = fraud_flag or step.kind == "person" or session["status"] == "escalated" or request is not None
    new_status = "resolved" if step.kind == "solved" else "escalated" if needs_human else "active"
    updated_session = db.update_session_state(
        session["id"],
        status=new_status,
        department=d["topic"] if scored else None,
        fraud_flag=fraud_flag or session["fraud_flag"],
    )
    assert updated_session is not None

    db.add_audit_event(
        session["id"],
        "customer" if step.kind == "solved" else "system",
        {"solved": "customer_resolved", "fraud": "fraud_escalated", "ask": "larisa_asked"}.get(step.kind, "routed"),
        {
            "message_id": customer_msg["id"],
            "department": route_result["department"],
            "probability": route_result["probability"],
            "action": step.action,
            "stt_ms": stt_ms,
            "route_ms": d["route_ms"],
            "login_required": d["login_required"],
        },
    )

    if request:
        db.add_audit_event(
            session["id"], "customer", "request_created",
            {"request_id": request["id"], "service": request["service"], "title": request["title"]},
        )

    await ws_manager.broadcast_operator(
        {
            "event": {"escalated": "escalation_alert", "resolved": "session_resolved"}.get(new_status, "resume_updated"),
            "session": updated_session,
            "message": customer_msg,
            "ai_message": ai_msg,
        }
    )

    return TurnResponse(
        customer_message=MessageOut(**customer_msg),
        ai_message=MessageOut(**ai_msg),
        session=SessionOut(**updated_session),
        spoken_text_en=d["spoken_en"],
        login_required=d["login_required"],
        banking_hint=d["hint"],
        quick_replies=step.buttons,
        sms=d.get("sms"),
    )


@app.get("/api/knowledge/status")
def knowledge_status():
    return retriever.status()


@app.get("/api/tts/voices")
def tts_voices():
    return {"voices": list_available_voices()}


@app.post("/api/tts")
async def tts_romanian(payload: TtsRequest):
    if not is_tts_available():
        raise HTTPException(status_code=503, detail="Local Romanian TTS model is not installed.")
    try:
        wav_bytes = await run_in_threadpool(synthesize_romanian_wav, payload.text, payload.voice)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"TTS synthesis failed: {exc}") from exc
    return Response(content=wav_bytes, media_type="audio/wav")


@app.get("/api/health", response_model=HealthOut)
def health():
    return HealthOut(
        status="ok",
        offline_only=True,
        adapters=adapters.status,
        db_path=str(db.get_db_path()),
    )


@app.post("/api/sessions", response_model=SessionOut, status_code=status.HTTP_201_CREATED)
async def create_session(
    response: Response,
    payload: CreateSessionRequest | None = None,
    customer_token: str | None = Cookie(default=None, alias=CUSTOMER_COOKIE),
    account_token: str | None = Cookie(default=None, alias=ACCOUNT_COOKIE),
):
    alias = payload.customer_alias if payload else None
    # A signed-in customer's chat carries their name from the start.
    session = db.create_session(
        customer_alias=alias, is_seeded=False, customer=_current_customer(account_token)
    )
    response.set_cookie(
        key=CUSTOMER_COOKIE,
        value=_append_customer_session_cookie(customer_token, session["id"]),
        httponly=True,
        samesite="lax",
    )
    await ws_manager.broadcast_operator({"event": "session_created", "session": session})
    return SessionOut(**session)


@app.get("/api/sessions/{session_id}", response_model=SessionDetailOut)
def get_session_detail(
    session_id: str,
    customer_token: str | None = Cookie(default=None, alias=CUSTOMER_COOKIE),
    operator_token: str | None = Cookie(default=None, alias=OPERATOR_COOKIE),
):
    _require_customer_or_operator(session_id, customer_token, operator_token)
    session = db.get_session(session_id)
    if not session:
        raise HTTPException(status_code=404, detail="Session not found.")
    messages = [MessageOut(**m) for m in db.get_messages(session_id)]
    return SessionDetailOut(**session, messages=messages, requests=[RequestOut(**r) for r in db.list_requests(session_id)])


@app.post("/api/sessions/{session_id}/text", response_model=TurnResponse)
async def post_text_message(
    session_id: str,
    payload: TextMessageRequest,
    customer_token: str | None = Cookie(default=None, alias=CUSTOMER_COOKIE),
    operator_token: str | None = Cookie(default=None, alias=OPERATOR_COOKIE),
    account_token: str | None = Cookie(default=None, alias=ACCOUNT_COOKIE),
):
    _require_customer_or_operator(session_id, customer_token, operator_token)
    session = db.get_session(session_id)
    if not session:
        raise HTTPException(status_code=404, detail="Session not found.")
    customer = _current_customer(account_token)
    if customer:
        db.attach_customer(session_id, customer)  # a chat started before signing in joins the account
        session = db.get_session(session_id) or session
    return await _process_customer_turn(
        session,
        input_type="text",
        raw_text=payload.text,
        customer=customer,
    )


@app.post("/api/sessions/{session_id}/voice", response_model=TurnResponse)
async def post_voice_message(
    session_id: str,
    audio: UploadFile = File(...),
    client_transcript: str | None = Form(default=None),
    customer_token: str | None = Cookie(default=None, alias=CUSTOMER_COOKIE),
    operator_token: str | None = Cookie(default=None, alias=OPERATOR_COOKIE),
    account_token: str | None = Cookie(default=None, alias=ACCOUNT_COOKIE),
):
    _require_customer_or_operator(session_id, customer_token, operator_token)
    session = db.get_session(session_id)
    if not session:
        raise HTTPException(status_code=404, detail="Session not found.")
    if session["status"] == "resolved":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Session is already resolved. Start a new session.",
        )

    raw_bytes = await audio.read()
    wav_path: str | None = None
    try:
        wav_path = await run_in_threadpool(convert_to_16k_mono_wav, raw_bytes, audio.filename or "upload.webm")
        t0 = time.perf_counter()
        if db.is_stub_mode() and client_transcript and client_transcript.strip():
            # In stub mode (no local Whisper weights), preserve the exact words spoken by the user
            # instead of substituting hardcoded sample transcripts.
            stt_out = {"text": client_transcript.strip(), "also": ""}
        else:
            stt_out = await run_in_threadpool(adapters.transcribe, wav_path)
        stt_ms = int((time.perf_counter() - t0) * 1000)
    except AudioConversionError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    finally:
        safe_unlink(wav_path)

    transcript = (stt_out.get("text") or "").strip()
    also_text = (stt_out.get("also") or "").strip()
    if not transcript:
        raise HTTPException(status_code=422, detail="No speech detected in audio.")

    customer = _current_customer(account_token)
    if customer:
        db.attach_customer(session_id, customer)
        session = db.get_session(session_id) or session
    return await _process_customer_turn(
        session,
        input_type="voice",
        raw_text=transcript,
        also_text=also_text,
        stt_ms=stt_ms,
        customer=customer,
    )


@app.patch("/api/messages/{message_id}/transcript", response_model=TurnResponse)
async def edit_message_transcript(
    message_id: str,
    payload: TranscriptEditRequest,
    customer_token: str | None = Cookie(default=None, alias=CUSTOMER_COOKIE),
    operator_token: str | None = Cookie(default=None, alias=OPERATOR_COOKIE),
    account_token: str | None = Cookie(default=None, alias=ACCOUNT_COOKIE),
):
    existing = db.get_message(message_id)
    if not existing:
        raise HTTPException(status_code=404, detail="Message not found.")
    session_id = existing["session_id"]
    _require_customer_or_operator(session_id, customer_token, operator_token)
    session = db.get_session(session_id)
    if not session:
        raise HTTPException(status_code=404, detail="Session not found.")

    safe_edited = mask_card_numbers(payload.edited_text)
    messages = db.get_messages(session_id)
    place = next(i for i, x in enumerate(messages) if x["id"] == message_id)
    # Correcting one message may lift its own alarm, but not an alarm raised by another message.
    others = [
        x
        for x in messages
        if session["status"] == "escalated" and x["id"] != message_id and x.get("action") == "human"
    ]
    fraud_before = any(x.get("department") == "FRAUD" for x in others)
    d = await _decide(
        {**session, "status": "escalated" if others else "active", "fraud_flag": fraud_before},
        safe_edited,
        messages[:place],
        signed_in=_current_customer(account_token) is not None,
    )
    step, route_result, fraud_flag = d["step"], d["route"], d["fraud"]

    updated_msg = db.update_message_transcript(
        message_id=message_id,
        edited_text=safe_edited,
        normalized_text=d["normalized"],
        department=route_result["department"],
        probability=route_result["probability"],
        all_scores=route_result["all"],
        action=step.action,
        route_ms=d["route_ms"],
    )
    assert updated_msg is not None

    ai_msg: dict | None = None
    if session["control_mode"] == "ai":
        ai_msg = db.add_message(
            session_id=session_id,
            sender="ai_agent",
            input_type="text",
            raw_text=step.reply,
            department=route_result["department"],
        )

    needs_human = fraud_flag or step.kind == "person" or bool(others)
    new_status = "resolved" if step.kind == "solved" and ai_msg else "escalated" if needs_human else "active"
    updated_session = db.update_session_state(
        session_id,
        status=new_status,
        department=route_result["department"],
        fraud_flag=fraud_flag or fraud_before,
    )
    assert updated_session is not None

    db.add_audit_event(
        session_id,
        "customer",
        "transcript_edited",
        {
            "message_id": message_id,
            "previous_text": existing["raw_text"],
            "edited_text": safe_edited,
            "new_department": route_result["department"],
            "probability": route_result["probability"],
        },
    )

    await ws_manager.broadcast_operator(
        {
            "event": "escalation_alert" if new_status == "escalated" else "resume_updated",
            "session": updated_session,
            "message": updated_msg,
            "ai_message": ai_msg,
        }
    )

    return TurnResponse(
        customer_message=MessageOut(**updated_msg),
        ai_message=MessageOut(**ai_msg) if ai_msg else None,
        session=SessionOut(**updated_session),
        spoken_text_en=d["spoken_en"] if ai_msg else None,
        login_required=d["login_required"] and ai_msg is not None,
        quick_replies=step.buttons if ai_msg else [],
    )


@app.post("/api/customer/register", response_model=CustomerOut, status_code=status.HTTP_201_CREATED)
def customer_register(payload: CustomerRegisterRequest, response: Response):
    customer = db.create_customer(payload.name, payload.email, hash_password(payload.password))
    if customer is None:
        raise HTTPException(status_code=409, detail="Există deja un cont cu acest email.")
    _set_account_cookie(response, customer["id"])
    return CustomerOut(**customer)


@app.post("/api/customer/login", response_model=CustomerOut)
def customer_login(payload: CustomerLoginRequest, response: Response):
    customer = db.get_customer_by_email(payload.email)
    # Same answer for an unknown email and a wrong password.
    if not customer or not verify_password(payload.password, customer["password_hash"]):
        raise HTTPException(status_code=401, detail="Email sau parolă greșită.")
    _set_account_cookie(response, customer["id"])
    return CustomerOut(**customer)


@app.post("/api/customer/logout")
def customer_logout(response: Response):
    response.delete_cookie(ACCOUNT_COOKIE)
    return {"ok": True}


@app.get("/api/customer/me", response_model=CustomerOut | None)
def customer_me(account_token: str | None = Cookie(default=None, alias=ACCOUNT_COOKIE)):
    customer = _current_customer(account_token)
    return CustomerOut(**customer) if customer else None


@app.get("/api/customer/chats", response_model=list[ChatListItemOut])
def customer_chats(account_token: str | None = Cookie(default=None, alias=ACCOUNT_COOKIE)):
    """The signed-in customer's own chats. Anonymous visitors have no history."""
    customer = _current_customer(account_token)
    if not customer:
        raise HTTPException(status_code=401, detail="Autentifică-te pentru a vedea istoricul.")
    return [ChatListItemOut(**c) for c in db.list_customer_chats(customer["id"])]


@app.delete("/api/customer/chats/{session_id}")
async def customer_delete_chat(
    session_id: str,
    account_token: str | None = Cookie(default=None, alias=ACCOUNT_COOKIE),
):
    """Deletes one of the customer's own chats for good. Operators lose it too."""
    customer = _current_customer(account_token)
    if not customer:
        raise HTTPException(status_code=401, detail="Autentifică-te pentru a șterge conversații.")
    # Same answer for a missing chat and someone else's chat.
    if db.session_owner(session_id) != customer["id"]:
        raise HTTPException(status_code=404, detail="Conversația nu a fost găsită.")
    db.delete_session(session_id)
    await ws_manager.broadcast_operator({"event": "session_deleted", "session": {"id": session_id}})
    return {"ok": True}


@app.post("/api/customer/chats/{session_id}/open", response_model=SessionDetailOut)
def customer_open_chat(
    session_id: str,
    response: Response,
    customer_token: str | None = Cookie(default=None, alias=CUSTOMER_COOKIE),
    account_token: str | None = Cookie(default=None, alias=ACCOUNT_COOKIE),
):
    """Reopens one of the customer's own chats in this browser, so they can keep writing in it."""
    customer = _current_customer(account_token)
    if not customer:
        raise HTTPException(status_code=401, detail="Autentifică-te pentru a vedea istoricul.")
    session = db.get_session(session_id)
    # Same answer for a missing chat and someone else's chat.
    if not session or db.session_owner(session_id) != customer["id"]:
        raise HTTPException(status_code=404, detail="Conversația nu a fost găsită.")
    response.set_cookie(
        key=CUSTOMER_COOKIE,
        value=_append_customer_session_cookie(customer_token, session_id),
        httponly=True,
        samesite="lax",
    )
    messages = [MessageOut(**m) for m in db.get_messages(session_id)]
    return SessionDetailOut(**session, messages=messages, requests=[RequestOut(**r) for r in db.list_requests(session_id)])


app.include_router(make_router(lambda token: _current_customer(token), ACCOUNT_COOKIE))


@app.post("/api/operator/login")
def operator_login(payload: OperatorLoginRequest, response: Response):
    authenticated_email: str | None = None
    if payload.pin is not None:
        if not hmac.compare_digest(payload.pin, OPERATOR_PIN):
            raise HTTPException(status_code=401, detail="Invalid operator PIN.")
        authenticated_email = "operator@nistrubanca.md"
    elif payload.email is not None and payload.password is not None:
        email = payload.email.strip().lower()
        if not email.endswith("@nistrubanca.md") or len(email.split("@")[0]) == 0:
            raise HTTPException(status_code=401, detail="Corporate @nistrubanca.md email required.")
        if not payload.password.strip():
            raise HTTPException(status_code=401, detail="Password is required.")
        authenticated_email = email
    else:
        raise HTTPException(status_code=401, detail="Provide operator PIN or corporate email and password.")

    response.set_cookie(
        key=OPERATOR_COOKIE,
        value=_sign_value("operator"),
        httponly=True,
        samesite="lax",
    )
    return {"status": "authenticated", "email": authenticated_email}


@app.post("/api/operator/logout")
def operator_logout(response: Response):
    response.delete_cookie(OPERATOR_COOKIE)
    return {"status": "logged_out"}


@app.get("/api/operator/sessions", response_model=list[SessionOut])
def operator_list_sessions(
    recent_minutes: int | None = Query(default=None, ge=1, le=60 * 24 * 365),
    operator_token: str | None = Cookie(default=None, alias=OPERATOR_COOKIE),
):
    """With recent_minutes: the dashboard's current chats. Without: every chat."""
    _require_operator(operator_token)
    return [SessionOut(**s) for s in db.list_sessions(recent_minutes)]


@app.get("/api/operator/history", response_model=list[ChatListItemOut])
def operator_history(
    q: str = Query(default="", max_length=100),
    department: str | None = Query(default=None, max_length=20),
    status_filter: str | None = Query(default=None, alias="status", pattern="^(active|escalated|resolved)$"),
    kind: str | None = Query(default=None, pattern="^(account|anonymous)$"),
    days: int | None = Query(default=None, ge=1, le=3650),
    operator_token: str | None = Cookie(default=None, alias=OPERATOR_COOKIE),
):
    """Every customer chat ever, for the history tab, with search and filters."""
    _require_operator(operator_token)
    return [
        ChatListItemOut(**c)
        for c in db.search_history(q, department, status_filter, kind, days)
    ]


@app.get("/api/operator/sessions/{session_id}", response_model=SessionDetailOut)
def operator_get_session(
    session_id: str,
    operator_token: str | None = Cookie(default=None, alias=OPERATOR_COOKIE),
):
    _require_operator(operator_token)
    session = db.get_session(session_id)
    if not session:
        raise HTTPException(status_code=404, detail="Session not found.")
    messages = [MessageOut(**m) for m in db.get_messages(session_id)]
    return SessionDetailOut(**session, messages=messages, requests=[RequestOut(**r) for r in db.list_requests(session_id)])


@app.get("/api/operator/sessions/{session_id}/audit", response_model=list[AuditEventOut])
def operator_get_audit(
    session_id: str,
    operator_token: str | None = Cookie(default=None, alias=OPERATOR_COOKIE),
):
    _require_operator(operator_token)
    if not db.get_session(session_id):
        raise HTTPException(status_code=404, detail="Session not found.")
    return [AuditEventOut(**e) for e in db.get_audit_events(session_id)]


@app.post("/api/operator/sessions/{session_id}/takeover", response_model=SessionOut)
async def operator_takeover(
    session_id: str,
    operator_token: str | None = Cookie(default=None, alias=OPERATOR_COOKIE),
):
    _require_operator(operator_token)
    updated = db.update_session_state(session_id, control_mode="human", status="active")
    if not updated:
        raise HTTPException(status_code=404, detail="Session not found.")

    db.add_audit_event(session_id, "operator", "operator_takeover", {"control_mode": "human"})
    await ws_manager.send_to_customer(
        session_id,
        {"event": "operator_joined", "session": updated},
    )
    await ws_manager.broadcast_operator(
        {"event": "control_mode_changed", "session": updated},
    )
    return SessionOut(**updated)


@app.post("/api/operator/sessions/{session_id}/release", response_model=SessionOut)
async def operator_release(
    session_id: str,
    operator_token: str | None = Cookie(default=None, alias=OPERATOR_COOKIE),
):
    _require_operator(operator_token)
    updated = db.update_session_state(session_id, control_mode="ai")
    if not updated:
        raise HTTPException(status_code=404, detail="Session not found.")

    db.add_audit_event(session_id, "operator", "operator_release", {"control_mode": "ai"})
    await ws_manager.send_to_customer(
        session_id,
        {"event": "operator_left", "session": updated},
    )
    await ws_manager.broadcast_operator(
        {"event": "control_mode_changed", "session": updated},
    )
    return SessionOut(**updated)


@app.post("/api/operator/sessions/{session_id}/resolve", response_model=SessionOut)
async def operator_resolve(
    session_id: str,
    operator_token: str | None = Cookie(default=None, alias=OPERATOR_COOKIE),
):
    _require_operator(operator_token)
    existing = db.get_session(session_id)
    if not existing:
        raise HTTPException(status_code=404, detail="Session not found.")
    updated = db.update_session_state(session_id, status="resolved", control_mode="ai")
    assert updated is not None

    db.add_audit_event(session_id, "operator", "operator_resolved", {"status": "resolved"})
    await ws_manager.send_to_customer(
        session_id,
        {"event": "session_resolved", "session": updated},
    )
    await ws_manager.broadcast_operator(
        {"event": "control_mode_changed", "session": updated},
    )
    return SessionOut(**updated)


@app.post("/api/operator/sessions/{session_id}/reply", response_model=MessageOut)
async def operator_reply(
    session_id: str,
    payload: OperatorReplyRequest,
    operator_token: str | None = Cookie(default=None, alias=OPERATOR_COOKIE),
):
    _require_operator(operator_token)
    session = db.get_session(session_id)
    if not session:
        raise HTTPException(status_code=404, detail="Session not found.")

    if session["control_mode"] != "human":
        session = db.update_session_state(session_id, control_mode="human")
        assert session is not None

    msg = db.add_message(
        session_id=session_id,
        sender="operator",
        input_type="text",
        raw_text=mask_card_numbers(payload.text),
        department=session["department"],
    )
    updated_session = db.update_session_state(session_id)
    assert updated_session is not None

    await ws_manager.send_to_customer(
        session_id,
        {"event": "operator_message", "message": msg, "session": updated_session},
    )
    await ws_manager.broadcast_operator(
        {"event": "message_added", "message": msg, "session": updated_session},
    )
    return MessageOut(**msg)


async def _tell_customer(session: dict, request: dict, text: str, buttons: list[str]) -> dict:
    """Writes the decision in the customer's chat, and lets the operators know. Returns the new state of the session."""
    msg = db.add_message(
        session_id=session["id"], sender="operator", input_type="text", raw_text=text, department=session["department"]
    )
    # The chat waits for a person only while a request waits for one (or a person has the chat, or it is a scam).
    still_waiting = db.pending_request_count(session["id"]) > 0
    new_status = "escalated" if (still_waiting or session["fraud_flag"]) else "active"
    if session["status"] == "resolved":
        new_status = "resolved"
    updated = db.update_session_state(session["id"], status=new_status)
    assert updated is not None
    await ws_manager.send_to_customer(
        session["id"],
        {"event": "operator_message", "message": msg, "session": updated, "quick_replies": buttons, "request": request},
    )
    await ws_manager.broadcast_operator({"event": "message_added", "message": msg, "session": updated})
    return updated


@app.post("/api/operator/requests/{request_id}/approve", response_model=RequestOut)
async def operator_approve_request(
    request_id: str,
    operator_token: str | None = Cookie(default=None, alias=OPERATOR_COOKIE),
):
    """The operator confirms the request: the bank does it now and the customer is told in the chat."""
    _require_operator(operator_token)
    request = db.get_request(request_id)
    if not request:
        raise HTTPException(status_code=404, detail="Request not found.")
    # Claim it first: two operators pressing the button together must not run it twice.
    if db.decide_request(request_id, "approving", None, "") is None:
        raise HTTPException(status_code=409, detail="This request was already decided.")
    session = db.get_session(request["session_id"])
    assert session is not None

    try:
        turn = await run_in_threadpool(
            larisa_agent.execute_approved, request["service"], request["customer_id"], request["customer_name"], request["data"]
        )
    except bankdb.BankError as exc:
        text = f"Un operator a confirmat cererea ta, dar banca nu a putut-o face: {exc.message} Nu s-a făcut nicio operațiune."
        done = db.decide_request(request_id, "failed", exc.message, text, expect="approving")
        buttons: list[str] = []
    else:
        text, buttons = turn.reply, turn.buttons
        done = db.decide_request(request_id, "approved", None, text, expect="approving")
        if turn.state:  # a credit offer: the customer answers with the buttons
            db.set_agent_state(session["id"], turn.state)
    assert done is not None
    db.add_audit_event(
        session["id"], "operator", "request_approved" if done["status"] == "approved" else "request_failed",
        {"request_id": request_id, "service": request["service"], "title": request["title"], "note": done["note"]},
    )
    await _tell_customer(session, RequestOut(**done).model_dump(), text, buttons)
    return RequestOut(**done)


@app.post("/api/operator/requests/{request_id}/reject", response_model=RequestOut)
async def operator_reject_request(
    request_id: str,
    payload: RequestDecision,
    operator_token: str | None = Cookie(default=None, alias=OPERATOR_COOKIE),
):
    """The operator does not confirm the request: nothing happens in the bank and the customer is told why."""
    _require_operator(operator_token)
    request = db.get_request(request_id)
    if not request:
        raise HTTPException(status_code=404, detail="Request not found.")
    note = (payload.note or "").strip() or None
    text = "Un operator a analizat cererea ta și nu a putut-o confirma."
    if note:
        text += f" Motiv: {mask_card_numbers(note)}."
    text += " Nu s-a făcut nicio operațiune. Dacă vrei, mă poți ruga din nou sau poți scrie că vrei să vorbești cu un operator."
    done = db.decide_request(request_id, "rejected", note, text)
    if done is None:
        raise HTTPException(status_code=409, detail="This request was already decided.")
    session = db.get_session(request["session_id"])
    assert session is not None
    db.add_audit_event(
        session["id"], "operator", "request_rejected",
        {"request_id": request_id, "service": request["service"], "title": request["title"], "note": note},
    )
    await _tell_customer(session, RequestOut(**done).model_dump(), text, [])
    return RequestOut(**done)


@app.websocket("/ws/customer/{session_id}")
async def ws_customer(websocket: WebSocket, session_id: str):
    cust_cookie = websocket.cookies.get(CUSTOMER_COOKIE)
    op_cookie = websocket.cookies.get(OPERATOR_COOKIE)
    if session_id not in _extract_customer_sessions(cust_cookie) and _verify_signed_value(op_cookie) != "operator":
        await websocket.close(code=1008)
        return

    await ws_manager.connect_customer(session_id, websocket)
    try:
        while True:
            await websocket.receive_text()
    except WebSocketDisconnect:
        ws_manager.disconnect_customer(session_id, websocket)


@app.websocket("/ws/operator")
async def ws_operator(websocket: WebSocket):
    op_cookie = websocket.cookies.get(OPERATOR_COOKIE)
    if _verify_signed_value(op_cookie) != "operator":
        await websocket.close(code=1008)
        return

    await ws_manager.connect_operator(websocket)
    try:
        while True:
            await websocket.receive_text()
    except WebSocketDisconnect:
        ws_manager.disconnect_operator(websocket)


if FRONTEND_DIST.exists():
    assets_dir = FRONTEND_DIST / "assets"
    if assets_dir.exists():
        app.mount("/assets", StaticFiles(directory=str(assets_dir)), name="assets")

    @app.get("/{full_path:path}")
    def serve_spa(full_path: str):
        if full_path.startswith("api/") or full_path.startswith("ws/"):
            raise HTTPException(status_code=404, detail="Not found.")
        if full_path:
            candidate = (FRONTEND_DIST / full_path).resolve()
            if candidate.is_relative_to(FRONTEND_DIST.resolve()) and candidate.is_file():
                return FileResponse(str(candidate))
        return FileResponse(str(FRONTEND_DIST / "index.html"))
