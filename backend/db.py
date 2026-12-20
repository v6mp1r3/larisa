import json
import os
import sqlite3
import uuid
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable, Iterator

from backend.resume import build_conversation_summary, build_live_resume

DATA_DIR = Path(__file__).resolve().parent / "data"
# Separate files, so numbers invented in practice mode never show up next to real ones.
STUB_DB_PATH = DATA_DIR / "bank_demo.db"
LIVE_DB_PATH = DATA_DIR / "bank_live.db"


def is_stub_mode() -> bool:
    return os.getenv("DEMO_STUB_MODE", "1").strip() == "1"


def get_db_path() -> Path:
    env_path = os.getenv("DEMO_DB_PATH")
    if env_path:
        return Path(env_path)
    return STUB_DB_PATH if is_stub_mode() else LIVE_DB_PATH


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


@contextmanager
def _connect() -> Iterator[sqlite3.Connection]:
    db_path = get_db_path()
    db_path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(db_path), check_same_thread=False)
    conn.row_factory = sqlite3.Row
    try:
        conn.execute("PRAGMA journal_mode=WAL;")
        conn.execute("PRAGMA foreign_keys=ON;")
        with conn:
            yield conn
    finally:
        conn.close()


def init_db() -> None:
    with _connect() as conn:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS sessions (
                id TEXT PRIMARY KEY,
                customer_alias TEXT NOT NULL,
                status TEXT NOT NULL,
                control_mode TEXT NOT NULL,
                department TEXT,
                fraud_flag INTEGER NOT NULL DEFAULT 0,
                live_resume TEXT NOT NULL DEFAULT '',
                summary_json TEXT,
                is_seeded INTEGER NOT NULL DEFAULT 0,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS messages (
                id TEXT PRIMARY KEY,
                session_id TEXT NOT NULL,
                sender TEXT NOT NULL,
                input_type TEXT NOT NULL,
                raw_text TEXT NOT NULL,
                normalized_text TEXT,
                edited_text TEXT,
                department TEXT,
                probability REAL,
                all_scores_json TEXT,
                action TEXT,
                stt_ms INTEGER,
                route_ms INTEGER,
                created_at TEXT NOT NULL,
                FOREIGN KEY(session_id) REFERENCES sessions(id) ON DELETE CASCADE
            );

            CREATE TABLE IF NOT EXISTS audit_events (
                id TEXT PRIMARY KEY,
                session_id TEXT NOT NULL,
                actor TEXT NOT NULL,
                event_type TEXT NOT NULL,
                details_json TEXT NOT NULL,
                created_at TEXT NOT NULL,
                FOREIGN KEY(session_id) REFERENCES sessions(id) ON DELETE CASCADE
            );

            CREATE TABLE IF NOT EXISTS customers (
                id TEXT PRIMARY KEY,
                name TEXT NOT NULL,
                email TEXT NOT NULL UNIQUE,
                password_hash TEXT NOT NULL,
                created_at TEXT NOT NULL
            );

            CREATE INDEX IF NOT EXISTS idx_messages_session ON messages(session_id, created_at);
            CREATE INDEX IF NOT EXISTS idx_audit_session ON audit_events(session_id, created_at);
            """
        )
        # Safe migration for existing SQLite files created before summary_json existed.
        cols = {row["name"] for row in conn.execute("PRAGMA table_info(sessions)").fetchall()}
        if "summary_json" not in cols:
            conn.execute("ALTER TABLE sessions ADD COLUMN summary_json TEXT;")


def _row_to_session(row: sqlite3.Row) -> dict:
    summary_raw = row["summary_json"] if "summary_json" in row.keys() else None
    summary = json.loads(summary_raw) if summary_raw else None
    session = {
        "id": row["id"],
        "customer_alias": row["customer_alias"],
        "status": row["status"],
        "control_mode": row["control_mode"],
        "department": row["department"],
        "fraud_flag": bool(row["fraud_flag"]),
        "live_resume": row["live_resume"],
        "conversation_summary": summary,
        "is_seeded": bool(row["is_seeded"]),
        "created_at": row["created_at"],
        "updated_at": row["updated_at"],
    }
    return session


def _row_to_message(row: sqlite3.Row) -> dict:
    scores = json.loads(row["all_scores_json"]) if row["all_scores_json"] else None
    return {
        "id": row["id"],
        "session_id": row["session_id"],
        "sender": row["sender"],
        "input_type": row["input_type"],
        "raw_text": row["raw_text"],
        "normalized_text": row["normalized_text"],
        "edited_text": row["edited_text"],
        "department": row["department"],
        "probability": row["probability"],
        "all_scores": scores,
        "action": row["action"],
        "stt_ms": row["stt_ms"],
        "route_ms": row["route_ms"],
        "created_at": row["created_at"],
    }


def _row_to_audit(row: sqlite3.Row) -> dict:
    return {
        "id": row["id"],
        "session_id": row["session_id"],
        "actor": row["actor"],
        "event_type": row["event_type"],
        "details": json.loads(row["details_json"]),
        "created_at": row["created_at"],
    }


def create_customer(name: str, email: str, password_hash: str) -> dict | None:
    """Returns the new customer, or None when the email is already registered."""
    customer = {
        "id": str(uuid.uuid4()),
        "name": name.strip(),
        "email": email.strip().lower(),
        "created_at": utc_now(),
    }
    try:
        with _connect() as conn:
            conn.execute(
                "INSERT INTO customers (id, name, email, password_hash, created_at) VALUES (?, ?, ?, ?, ?)",
                (customer["id"], customer["name"], customer["email"], password_hash, customer["created_at"]),
            )
    except sqlite3.IntegrityError:
        return None
    return customer


def get_customer_by_email(email: str) -> dict | None:
    with _connect() as conn:
        row = conn.execute("SELECT * FROM customers WHERE email = ?", (email.strip().lower(),)).fetchone()
    return dict(row) if row else None


def get_customer(customer_id: str) -> dict | None:
    with _connect() as conn:
        row = conn.execute("SELECT * FROM customers WHERE id = ?", (customer_id,)).fetchone()
    return dict(row) if row else None


def create_session(customer_alias: str | None = None, is_seeded: bool = False) -> dict:
    now = utc_now()
    session_id = str(uuid.uuid4())
    alias = (customer_alias or "").strip() or f"Client #{session_id[:4].upper()}"
    session = {
        "id": session_id,
        "customer_alias": alias,
        "status": "active",
        "control_mode": "ai",
        "department": None,
        "fraud_flag": False,
        "live_resume": "",
        "conversation_summary": None,
        "is_seeded": is_seeded,
        "created_at": now,
        "updated_at": now,
    }
    summary = build_conversation_summary(session, [])
    session["conversation_summary"] = summary
    session["live_resume"] = build_live_resume(session, [])

    with _connect() as conn:
        conn.execute(
            """
            INSERT INTO sessions (
                id, customer_alias, status, control_mode, department,
                fraud_flag, live_resume, summary_json, is_seeded, created_at, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                session["id"],
                session["customer_alias"],
                session["status"],
                session["control_mode"],
                session["department"],
                0,
                session["live_resume"],
                json.dumps(summary, ensure_ascii=False),
                1 if is_seeded else 0,
                now,
                now,
            ),
        )
    return session


def get_session(session_id: str) -> dict | None:
    with _connect() as conn:
        row = conn.execute("SELECT * FROM sessions WHERE id = ?", (session_id,)).fetchone()
    if not row:
        return None
    session = _row_to_session(row)
    if session["conversation_summary"] is None:
        session["conversation_summary"] = build_conversation_summary(session, get_messages(session_id))
    return session


def list_sessions() -> list[dict]:
    with _connect() as conn:
        rows = conn.execute(
            """
            SELECT * FROM sessions
            ORDER BY
                fraud_flag DESC,
                CASE status WHEN 'escalated' THEN 0 WHEN 'active' THEN 1 ELSE 2 END ASC,
                updated_at DESC
            """
        ).fetchall()
    sessions = [_row_to_session(r) for r in rows]
    for s in sessions:
        if s["conversation_summary"] is None:
            s["conversation_summary"] = build_conversation_summary(s, get_messages(s["id"]))
    return sessions


def get_messages(session_id: str) -> list[dict]:
    with _connect() as conn:
        rows = conn.execute(
            "SELECT * FROM messages WHERE session_id = ? ORDER BY created_at ASC",
            (session_id,),
        ).fetchall()
    return [_row_to_message(r) for r in rows]


def get_message(message_id: str) -> dict | None:
    with _connect() as conn:
        row = conn.execute("SELECT * FROM messages WHERE id = ?", (message_id,)).fetchone()
    return _row_to_message(row) if row else None


def add_message(
    session_id: str,
    sender: str,
    input_type: str,
    raw_text: str,
    normalized_text: str | None = None,
    edited_text: str | None = None,
    department: str | None = None,
    probability: float | None = None,
    all_scores: dict[str, float] | None = None,
    action: str | None = None,
    stt_ms: int | None = None,
    route_ms: int | None = None,
) -> dict:
    msg_id = str(uuid.uuid4())
    now = utc_now()
    scores_json = json.dumps(all_scores) if all_scores is not None else None
    with _connect() as conn:
        conn.execute(
            """
            INSERT INTO messages (
                id, session_id, sender, input_type, raw_text, normalized_text,
                edited_text, department, probability, all_scores_json,
                action, stt_ms, route_ms, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                msg_id,
                session_id,
                sender,
                input_type,
                raw_text,
                normalized_text,
                edited_text,
                department,
                probability,
                scores_json,
                action,
                stt_ms,
                route_ms,
                now,
            ),
        )
    return {
        "id": msg_id,
        "session_id": session_id,
        "sender": sender,
        "input_type": input_type,
        "raw_text": raw_text,
        "normalized_text": normalized_text,
        "edited_text": edited_text,
        "department": department,
        "probability": probability,
        "all_scores": all_scores,
        "action": action,
        "stt_ms": stt_ms,
        "route_ms": route_ms,
        "created_at": now,
    }


def update_message_transcript(
    message_id: str,
    edited_text: str,
    normalized_text: str,
    department: str,
    probability: float,
    all_scores: dict[str, float],
    action: str,
    route_ms: int,
) -> dict | None:
    with _connect() as conn:
        conn.execute(
            """
            UPDATE messages
            SET edited_text = ?, normalized_text = ?, department = ?,
                probability = ?, all_scores_json = ?, action = ?, route_ms = ?
            WHERE id = ?
            """,
            (
                edited_text,
                normalized_text,
                department,
                probability,
                json.dumps(all_scores),
                action,
                route_ms,
                message_id,
            ),
        )
    return get_message(message_id)


def update_session_state(
    session_id: str,
    *,
    status: str | None = None,
    control_mode: str | None = None,
    department: str | None = None,
    fraud_flag: bool | None = None,
) -> dict | None:
    current = get_session(session_id)
    if not current:
        return None

    new_status = status if status is not None else current["status"]
    new_mode = control_mode if control_mode is not None else current["control_mode"]
    new_dept = department if department is not None else current["department"]
    new_fraud = fraud_flag if fraud_flag is not None else current["fraud_flag"]

    updated = {
        **current,
        "status": new_status,
        "control_mode": new_mode,
        "department": new_dept,
        "fraud_flag": new_fraud,
        "updated_at": utc_now(),
    }
    msgs = get_messages(session_id)
    summary = build_conversation_summary(updated, msgs)
    updated["conversation_summary"] = summary
    updated["live_resume"] = build_live_resume(updated, msgs)

    with _connect() as conn:
        conn.execute(
            """
            UPDATE sessions
            SET status = ?, control_mode = ?, department = ?,
                fraud_flag = ?, live_resume = ?, summary_json = ?, updated_at = ?
            WHERE id = ?
            """,
            (
                updated["status"],
                updated["control_mode"],
                updated["department"],
                1 if updated["fraud_flag"] else 0,
                updated["live_resume"],
                json.dumps(summary, ensure_ascii=False),
                updated["updated_at"],
                session_id,
            ),
        )
    return updated


def add_audit_event(session_id: str, actor: str, event_type: str, details: dict) -> dict:
    event_id = str(uuid.uuid4())
    now = utc_now()
    with _connect() as conn:
        conn.execute(
            """
            INSERT INTO audit_events (id, session_id, actor, event_type, details_json, created_at)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (event_id, session_id, actor, event_type, json.dumps(details), now),
        )
    return {
        "id": event_id,
        "session_id": session_id,
        "actor": actor,
        "event_type": event_type,
        "details": details,
        "created_at": now,
    }


def get_audit_events(session_id: str) -> list[dict]:
    with _connect() as conn:
        rows = conn.execute(
            "SELECT * FROM audit_events WHERE session_id = ? ORDER BY created_at ASC",
            (session_id,),
        ).fetchall()
    return [_row_to_audit(r) for r in rows]


def seed_demo_sessions(score: Callable[[str], dict] | None = None) -> None:
    """Seeds 3 example sessions if the DB is empty (invented customers and messages only).

    score: in live mode, the real pipeline. It replaces every invented result below
    (department, probability, action, reply, timing) with what the models really answer.
    """
    if list_sessions():
        return

    seeds = [
        {
            "alias": "Client #201 (Chișinău)",
            "text": "M-a sunat cineva типа de la bancă și mi-a cerut код din SMS, acum lipsesc bani.",
            "dept": "FRAUD",
            "prob": 0.94,
            "action": "human",
            "status": "escalated",
            "fraud_flag": True,
            "reply": (
                "Alertă de securitate (FRAUD): am escaladat imediat sesiunea către un specialist antifraudă."
            ),
        },
        {
            "alias": "Client #202 (Bălți)",
            "text": "Vreau să ridic лимит la карта, că plec în отпуск mâine.",
            "dept": "CARD",
            "prob": 0.91,
            "action": "auto",
            "status": "active",
            "fraud_flag": False,
            "reply": (
                "Cererea a fost direcționată către departamentul Carduri (CARD). "
                "Puteți ajusta limita zilnică direct din aplicație sau aici."
            ),
        },
        {
            "alias": "Client #203 (Orhei)",
            "text": "Pot să pogasesc creditul досрочно, fără штраф?",
            "dept": "CREDIT",
            "prob": 0.88,
            "action": "auto",
            "status": "active",
            "fraud_flag": False,
            "reply": (
                "Cererea a fost direcționată către departamentul Credite (CREDIT). "
                "Rambursarea anticipată este disponibilă fără comision pentru contractele standard."
            ),
        },
    ]

    for item in seeds:
        item = {
            "normalized": item["text"],
            "all": {item["dept"]: item["prob"]},
            "input_type": "voice",
            "stt_ms": 820,
            "route_ms": 95,
            **item,
        }
        if score:
            item.update(score(item["text"]), input_type="text", stt_ms=None)  # nobody spoke
        sess = create_session(customer_alias=item["alias"], is_seeded=True)
        add_message(
            session_id=sess["id"],
            sender="customer",
            input_type=item["input_type"],
            raw_text=item["text"],
            normalized_text=item["normalized"],
            department=item["dept"],
            probability=item["prob"],
            all_scores=item["all"],
            action=item["action"],
            stt_ms=item["stt_ms"],
            route_ms=item["route_ms"],
        )
        add_message(
            session_id=sess["id"],
            sender="ai_agent",
            input_type="text",
            raw_text=item["reply"],
            department=item["dept"],
        )
        update_session_state(
            sess["id"],
            status=item["status"],
            department=item["dept"],
            fraud_flag=item["fraud_flag"],
        )
        add_audit_event(
            sess["id"],
            "system",
            "fraud_escalated" if item["fraud_flag"] else "routed",
            {"department": item["dept"], "probability": item["prob"], "seeded": True},
        )


def reset_db() -> None:
    db_path = get_db_path()
    for suffix in ("", "-wal", "-shm"):
        p = Path(f"{db_path}{suffix}")
        if p.exists():
            p.unlink()
    init_db()
    if is_stub_mode():
        seed_demo_sessions()
    # In live mode the server adds the examples at its next start, scored by the real models.


if __name__ == "__main__":
    import sys

    if "--reset" in sys.argv:
        reset_db()
        print(f"Reset database at {get_db_path()}")
        if not is_stub_mode():
            print("Restart the server to add the example clients, scored by the real models.")
    else:
        init_db()
        if is_stub_mode():
            seed_demo_sessions()
        print(f"Initialized database at {get_db_path()}")
