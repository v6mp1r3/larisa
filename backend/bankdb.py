"""Storage and rules for the simulated bank: account, transactions, cards, credits.

Every public function runs in one database transaction and raises BankError with a message
that is safe to show the customer.
"""
import hashlib
import json
import secrets
import uuid
from datetime import datetime, timedelta

from backend import accounts, banking, documents
from backend.db import _connect


class BankError(Exception):
    def __init__(self, message: str, status: int = 409):
        super().__init__(message)
        self.message, self.status = message, status


def init_bank_tables() -> None:
    with _connect() as conn:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS customer_profiles (
                customer_id TEXT PRIMARY KEY,
                phone TEXT NOT NULL,
                idnp_masked TEXT NOT NULL,
                FOREIGN KEY(customer_id) REFERENCES customers(id) ON DELETE CASCADE
            );
            CREATE TABLE IF NOT EXISTS bank_accounts (
                id TEXT PRIMARY KEY,
                customer_id TEXT NOT NULL UNIQUE,
                iban TEXT NOT NULL,
                balance REAL NOT NULL DEFAULT 0,
                created_at TEXT NOT NULL,
                FOREIGN KEY(customer_id) REFERENCES customers(id) ON DELETE CASCADE
            );
            CREATE TABLE IF NOT EXISTS bank_transactions (
                id TEXT PRIMARY KEY,
                account_id TEXT NOT NULL,
                kind TEXT NOT NULL,
                amount REAL NOT NULL,
                balance_after REAL NOT NULL,
                description TEXT NOT NULL,
                created_at TEXT NOT NULL,
                FOREIGN KEY(account_id) REFERENCES bank_accounts(id) ON DELETE CASCADE
            );
            CREATE TABLE IF NOT EXISTS bank_cards (
                id TEXT PRIMARY KEY,
                customer_id TEXT NOT NULL,
                card_type TEXT NOT NULL,
                holder TEXT NOT NULL,
                last4 TEXT NOT NULL,
                expires TEXT NOT NULL,
                branch TEXT NOT NULL,
                status TEXT NOT NULL,
                pin_hash TEXT,
                created_at TEXT NOT NULL,
                ready_at TEXT NOT NULL,
                FOREIGN KEY(customer_id) REFERENCES customers(id) ON DELETE CASCADE
            );
            CREATE TABLE IF NOT EXISTS bank_deposits (
                id TEXT PRIMARY KEY,
                customer_id TEXT NOT NULL,
                amount REAL NOT NULL,
                months INTEGER NOT NULL,
                rate REAL NOT NULL,
                status TEXT NOT NULL,
                paid_months INTEGER NOT NULL DEFAULT 0,
                created_at TEXT NOT NULL,
                closed_at TEXT,
                FOREIGN KEY(customer_id) REFERENCES customers(id) ON DELETE CASCADE
            );
            CREATE TABLE IF NOT EXISTS bank_wallets (
                account_id TEXT NOT NULL,
                currency TEXT NOT NULL,
                balance REAL NOT NULL DEFAULT 0,
                PRIMARY KEY (account_id, currency)
            );
            CREATE TABLE IF NOT EXISTS bank_otps (
                id TEXT PRIMARY KEY,
                customer_id TEXT NOT NULL,
                action TEXT NOT NULL,
                params_hash TEXT NOT NULL,
                code_hash TEXT NOT NULL,
                expires_at TEXT NOT NULL,
                attempts INTEGER NOT NULL DEFAULT 0,
                used INTEGER NOT NULL DEFAULT 0
            );
            CREATE TABLE IF NOT EXISTS bank_bills (
                id TEXT PRIMARY KEY,
                customer_id TEXT NOT NULL,
                provider TEXT NOT NULL,
                ref TEXT NOT NULL,
                period TEXT NOT NULL,
                amount REAL NOT NULL,
                paid_at TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS bank_credits (
                id TEXT PRIMARY KEY,
                customer_id TEXT NOT NULL,
                amount REAL NOT NULL,
                months INTEGER NOT NULL,
                rate REAL NOT NULL,
                apr REAL NOT NULL,
                fee REAL NOT NULL,
                monthly_payment REAL NOT NULL,
                income REAL NOT NULL,
                employment TEXT NOT NULL,
                obligations REAL NOT NULL,
                purpose TEXT NOT NULL,
                dti REAL NOT NULL,
                status TEXT NOT NULL,
                reason TEXT NOT NULL,
                paid_installments INTEGER NOT NULL DEFAULT 0,
                created_at TEXT NOT NULL,
                review_until TEXT,
                disbursed_at TEXT,
                closed_at TEXT,
                FOREIGN KEY(customer_id) REFERENCES customers(id) ON DELETE CASCADE
            );
            """
        )
        _migrate(conn)


def _ensure_column(conn, table: str, column: str, ddl: str) -> None:
    if column not in [row["name"] for row in conn.execute(f"PRAGMA table_info({table})")]:
        conn.execute(f"ALTER TABLE {table} ADD COLUMN {column} {ddl}")


def _migrate(conn) -> None:
    _ensure_column(conn, "bank_cards", "daily_limit", "INTEGER NOT NULL DEFAULT 10000")
    _ensure_column(conn, "bank_cards", "online_enabled", "INTEGER NOT NULL DEFAULT 1")
    _ensure_column(conn, "bank_cards", "atm_enabled", "INTEGER NOT NULL DEFAULT 1")
    for col, ddl in (
        ("birth_date", "TEXT"), ("citizenship", "TEXT"), ("id_doc", "TEXT"), ("city", "TEXT"), ("street", "TEXT"),
        ("postal_code", "TEXT"), ("employment_status", "TEXT"), ("employer", "TEXT"), ("position", "TEXT"),
        ("lang", "TEXT NOT NULL DEFAULT 'ro'"), ("notify_sms", "INTEGER NOT NULL DEFAULT 1"), ("notify_email", "INTEGER NOT NULL DEFAULT 1"),
    ):
        _ensure_column(conn, "customer_profiles", col, ddl)
    _ensure_column(conn, "bank_transactions", "currency", "TEXT NOT NULL DEFAULT 'MDL'")
    _ensure_column(conn, "bank_transactions", "card_id", "TEXT")


def _now() -> datetime:
    return banking.utc_now()


def _iso(d: datetime) -> str:
    return d.isoformat()


def _parse(s: str | None) -> datetime | None:
    return datetime.fromisoformat(s) if s else None


def _account(conn, customer_id: str) -> dict:
    row = conn.execute("SELECT * FROM bank_accounts WHERE customer_id = ?", (customer_id,)).fetchone()
    if row:
        return dict(row)
    acct = {"id": str(uuid.uuid4()), "customer_id": customer_id, "iban": banking.make_iban(), "balance": 0.0, "created_at": _iso(_now())}
    conn.execute(
        "INSERT INTO bank_accounts (id, customer_id, iban, balance, created_at) VALUES (:id, :customer_id, :iban, :balance, :created_at)",
        acct,
    )
    return acct


def _post(conn, acct: dict, amount: float, kind: str, description: str, currency: str = "MDL", card_id: str | None = None) -> None:
    """Adds money (positive) or takes it (negative) in one currency. Refuses to go below zero."""
    if currency == "MDL":
        current = acct["balance"]
    else:
        row = conn.execute("SELECT balance FROM bank_wallets WHERE account_id = ? AND currency = ?", (acct["id"], currency)).fetchone()
        current = row["balance"] if row else 0.0
    new_balance = round(current + amount, 2)
    if new_balance < 0:
        hint = "Alimentează contul și încearcă din nou." if currency == "MDL" else "Schimbă mai întâi valută."
        raise BankError(f"Sold insuficient: ai {current:,.2f} {currency}, operațiunea cere {abs(amount):,.2f} {currency}. {hint}")
    if currency == "MDL":
        conn.execute("UPDATE bank_accounts SET balance = ? WHERE id = ?", (new_balance, acct["id"]))
        acct["balance"] = new_balance
    else:
        conn.execute(
            "INSERT INTO bank_wallets (account_id, currency, balance) VALUES (?, ?, ?) "
            "ON CONFLICT(account_id, currency) DO UPDATE SET balance = excluded.balance",
            (acct["id"], currency, new_balance),
        )
    conn.execute(
        "INSERT INTO bank_transactions (id, account_id, kind, amount, balance_after, description, created_at, currency, card_id) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
        (str(uuid.uuid4()), acct["id"], kind, amount, new_balance, description, _iso(_now()), currency, card_id),
    )


def _profile(conn, customer_id: str) -> dict | None:
    row = conn.execute("SELECT * FROM customer_profiles WHERE customer_id = ?", (customer_id,)).fetchone()
    return dict(row) if row else None


def _need_profile(conn, customer_id: str) -> None:
    if not _profile(conn, customer_id):
        raise BankError("Completează mai întâi datele personale (telefon și IDNP).")


def _card_view(row: dict) -> dict:
    status = row["status"]
    if status == "requested":
        status = "preparing" if _now() < _parse(row["ready_at"]) else "ready"
    kind = banking.CARD_TYPES.get(row["card_type"], {"name": row["card_type"], "issue_fee": 0})
    return {
        "id": row["id"], "name": kind["name"], "card_type": row["card_type"], "holder": row["holder"],
        "number": f"9701 •••• •••• {row['last4']}", "expires": row["expires"], "branch": row["branch"],
        "status": status, "created_at": row["created_at"],
        "daily_limit": row["daily_limit"], "online_enabled": bool(row["online_enabled"]), "atm_enabled": bool(row["atm_enabled"]),
        "max_limit": banking.MAX_DAILY_LIMIT.get(row["card_type"], 10_000),
    }


def _credit_view(row: dict) -> dict:
    out = {k: row[k] for k in (
        "id", "amount", "months", "rate", "apr", "fee", "monthly_payment", "income", "employment", "obligations",
        "purpose", "dti", "status", "reason", "paid_installments", "created_at", "disbursed_at", "closed_at",
    )}
    if row["status"] == "active" and row["disbursed_at"]:
        n = row["paid_installments"]
        out["next_due"] = _iso(banking.add_months(_parse(row["disbursed_at"]), n + 1))
        out["remaining_principal"] = banking.remaining_principal(row["amount"], row["months"], row["rate"], n)
    return out


def _deposit_view(row: dict) -> dict:
    monthly = round(row["amount"] * row["rate"] / 100 / 12, 2)
    return {
        "id": row["id"], "amount": row["amount"], "months": row["months"], "rate": row["rate"], "status": row["status"],
        "paid_months": row["paid_months"], "monthly_interest": monthly, "created_at": row["created_at"], "closed_at": row["closed_at"],
    }


def _refresh_reviews(conn, customer_id: str) -> None:
    """A credit under review gets its answer once the waiting time has passed."""
    now = _now()
    for row in conn.execute("SELECT * FROM bank_credits WHERE customer_id = ? AND status = 'in_review'", (customer_id,)).fetchall():
        if now >= _parse(row["review_until"]):
            outcome = banking.review_outcome(row["dti"])
            reason = (
                "Aprobat de specialist."
                if outcome == "approved"
                else "Respins de specialist: îndatorare prea mare."
            )
            conn.execute("UPDATE bank_credits SET status = ?, reason = ? WHERE id = ?", (outcome, reason, row["id"]))


def overview(customer_id: str) -> dict:
    with _connect() as conn:
        _refresh_reviews(conn, customer_id)
        acct = _account(conn, customer_id)
        txs = conn.execute(
            "SELECT kind, amount, balance_after, description, created_at, currency FROM bank_transactions WHERE account_id = ? ORDER BY created_at DESC, rowid DESC LIMIT 15",
            (acct["id"],),
        ).fetchall()
        cards = conn.execute("SELECT * FROM bank_cards WHERE customer_id = ? ORDER BY created_at DESC", (customer_id,)).fetchall()
        credits = conn.execute("SELECT * FROM bank_credits WHERE customer_id = ? ORDER BY created_at DESC", (customer_id,)).fetchall()
        deposits = conn.execute("SELECT * FROM bank_deposits WHERE customer_id = ? ORDER BY created_at DESC", (customer_id,)).fetchall()
        profile = _profile(conn, customer_id)
        wallets = {w["currency"]: w["balance"] for w in conn.execute("SELECT currency, balance FROM bank_wallets WHERE account_id = ?", (acct["id"],))}
        spent = {c["id"]: _spent_today(conn, c["id"]) for c in cards}
    card_views = []
    for c in cards:
        v = _card_view(dict(c))
        v["spent_today"] = spent[c["id"]]
        card_views.append(v)
    return {
        "profile": {
            "complete": profile is not None, "phone": profile["phone"] if profile else None, "idnp": profile["idnp_masked"] if profile else None,
            "employment_status": profile["employment_status"] if profile else None,
        },
        "account": {"iban": acct["iban"], "balance": acct["balance"], "currency": "MDL"},
        "transactions": [dict(t) for t in txs],
        "cards": card_views,
        "wallets": [{"currency": cur, "balance": wallets.get(cur, 0.0)} for cur in banking.CURRENCIES if cur != "MDL"],
        "credits": [_credit_view(dict(c)) for c in credits],
        "deposits": [_deposit_view(dict(d)) for d in deposits],
        "limits": {"branches": banking.BRANCHES, "merchants": banking.MERCHANTS},
    }


def save_profile(customer_id: str, phone: str, idnp: str) -> None:
    with _connect() as conn:
        conn.execute(
            "INSERT INTO customer_profiles (customer_id, phone, idnp_masked) VALUES (?, ?, ?) "
            "ON CONFLICT(customer_id) DO UPDATE SET phone = excluded.phone, idnp_masked = excluded.idnp_masked",
            (customer_id, phone, "*" * 10 + idnp[-3:]),
        )


def deposit(customer_id: str, amount: float) -> None:
    with _connect() as conn:
        _post(conn, _account(conn, customer_id), amount, "deposit", "Depunere numerar (demo)")


# ---- cards ----
def request_card(customer_id: str, customer_name: str, card_type: str, branch: str) -> None:
    kind = banking.CARD_TYPES[card_type]
    if branch not in banking.BRANCHES:
        raise BankError("Alege o sucursală din listă.", 422)
    with _connect() as conn:
        _need_profile(conn, customer_id)
        live = conn.execute("SELECT COUNT(*) FROM bank_cards WHERE customer_id = ? AND status != 'closed'", (customer_id,)).fetchone()[0]
        if live >= banking.MAX_ACTIVE_CARDS:
            raise BankError(f"Poți avea cel mult {banking.MAX_ACTIVE_CARDS} carduri.")
        acct = _account(conn, customer_id)
        if kind["issue_fee"]:
            _post(conn, acct, -kind["issue_fee"], "fee", f"Comision emitere {kind['name']}")
        d = banking.new_card_details()
        now = _now()
        conn.execute(
            "INSERT INTO bank_cards (id, customer_id, card_type, holder, last4, expires, branch, status, pin_hash, created_at, ready_at, daily_limit) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, 'requested', NULL, ?, ?, ?)",
            (str(uuid.uuid4()), customer_id, card_type, banking.card_holder(customer_name), d["last4"], d["expires"], branch,
             _iso(now), _iso(now + timedelta(seconds=banking.CARD_PRODUCTION_SECONDS)), banking.DAILY_LIMIT[card_type]),
        )


def _card(conn, customer_id: str, card_id: str) -> dict:
    row = conn.execute("SELECT * FROM bank_cards WHERE id = ? AND customer_id = ?", (card_id, customer_id)).fetchone()
    if not row:
        raise BankError("Cardul nu a fost găsit.", 404)
    return dict(row)


def activate_card(customer_id: str, card_id: str, pin: str) -> None:
    with _connect() as conn:
        card = _card(conn, customer_id, card_id)
        view = _card_view(card)
        if view["status"] == "preparing":
            raise BankError("Cardul este încă în producție. Încearcă peste câteva secunde.")
        if view["status"] != "ready":
            raise BankError("Cardul este deja activat.")
        salt = secrets.token_hex(8)
        pin_hash = f"{salt}${hashlib.sha256((salt + pin).encode()).hexdigest()}"
        conn.execute("UPDATE bank_cards SET status = 'active', pin_hash = ? WHERE id = ?", (pin_hash, card_id))


def set_card_blocked(customer_id: str, card_id: str, blocked: bool) -> None:
    with _connect() as conn:
        card = _card(conn, customer_id, card_id)
        want, have = ("blocked", "active") if blocked else ("active", "blocked")
        if card["status"] != have:
            raise BankError("Doar un card activ poate fi blocat." if blocked else "Cardul nu este blocat.")
        conn.execute("UPDATE bank_cards SET status = ? WHERE id = ?", (want, card_id))


# ---- credits ----
def apply_credit(customer_id: str, amount: int, months: int, income: float, employment: str, obligations: float, purpose: str) -> dict:
    with _connect() as conn:
        _need_profile(conn, customer_id)
        _refresh_reviews(conn, customer_id)
        rows = conn.execute("SELECT * FROM bank_credits WHERE customer_id = ?", (customer_id,)).fetchall()
        pending = [r for r in rows if r["status"] in ("in_review", "approved")]
        active = [r for r in rows if r["status"] == "active"]
        if pending:
            raise BankError("Ai deja o cerere de credit în curs. Finalizeaz-o sau refuz-o înainte să trimiți alta.")
        if len(active) >= banking.MAX_ACTIVE_CREDITS:
            raise BankError(f"Poți avea cel mult {banking.MAX_ACTIVE_CREDITS} credite active.")
        if sum(r["amount"] for r in active) + amount > banking.MAX_TOTAL_DEBT:
            raise BankError(f"Datoria totală la Nistru Banca nu poate depăși {banking.MAX_TOTAL_DEBT:,} MDL.")
        d = banking.decide_credit(amount, months, income, employment, obligations, sum(r["monthly_payment"] for r in active))
        now = _now()
        credit_id = str(uuid.uuid4())
        conn.execute(
            "INSERT INTO bank_credits (id, customer_id, amount, months, rate, apr, fee, monthly_payment, income, employment, obligations, "
            "purpose, dti, status, reason, paid_installments, created_at, review_until) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,0,?,?)",
            (credit_id, customer_id, amount, months, d["rate"], d["apr"], d["fee"], d["payment"], income, employment, obligations, purpose,
             d["dti"], d["status"], d["reason"], _iso(now),
             _iso(now + timedelta(seconds=banking.REVIEW_SECONDS)) if d["status"] == "in_review" else None),
        )
        return _credit_view(dict(conn.execute("SELECT * FROM bank_credits WHERE id = ?", (credit_id,)).fetchone()))


def _credit(conn, customer_id: str, credit_id: str) -> dict:
    row = conn.execute("SELECT * FROM bank_credits WHERE id = ? AND customer_id = ?", (credit_id, customer_id)).fetchone()
    if not row:
        raise BankError("Creditul nu a fost găsit.", 404)
    return dict(row)


def accept_credit(customer_id: str, credit_id: str) -> None:
    with _connect() as conn:
        _refresh_reviews(conn, customer_id)
        c = _credit(conn, customer_id, credit_id)
        if c["status"] != "approved":
            raise BankError("Doar o ofertă aprobată poate fi acceptată.")
        acct = _account(conn, customer_id)
        _post(conn, acct, c["amount"], "credit", f"Credit Simplu {c['amount']:,.0f} MDL, virat în cont")
        _post(conn, acct, -c["fee"], "fee", "Comision de acordare credit")
        conn.execute("UPDATE bank_credits SET status = 'active', disbursed_at = ? WHERE id = ?", (_iso(_now()), credit_id))


def decline_credit(customer_id: str, credit_id: str) -> None:
    with _connect() as conn:
        c = _credit(conn, customer_id, credit_id)
        if c["status"] not in ("approved", "in_review"):
            raise BankError("Această cerere nu mai poate fi refuzată.")
        conn.execute("UPDATE bank_credits SET status = 'declined', reason = 'Ai refuzat oferta.' WHERE id = ?", (credit_id,))


def credit_schedule(customer_id: str, credit_id: str) -> list[dict]:
    with _connect() as conn:
        c = _credit(conn, customer_id, credit_id)
    start = _parse(c["disbursed_at"]) or _now()
    rows = banking.schedule(c["amount"], c["months"], c["rate"])
    return [
        {**r, "due": _iso(banking.add_months(start, r["n"])), "paid": c["status"] in ("active", "closed") and r["n"] <= c["paid_installments"]}
        for r in rows
    ]


def pay_installment(customer_id: str, credit_id: str) -> None:
    """Demo clock: one month passes and the next installment is taken from the account."""
    with _connect() as conn:
        c = _credit(conn, customer_id, credit_id)
        if c["status"] != "active":
            raise BankError("Creditul nu este activ.")
        n = c["paid_installments"] + 1
        row = banking.schedule(c["amount"], c["months"], c["rate"])[n - 1]
        _post(conn, _account(conn, customer_id), -row["payment"], "installment", f"Rata {n}/{c['months']} credit {c['amount']:,.0f} MDL")
        done = n >= c["months"]
        conn.execute(
            "UPDATE bank_credits SET paid_installments = ?, status = ?, closed_at = ? WHERE id = ?",
            (n, "closed" if done else "active", _iso(_now()) if done else None, credit_id),
        )


def early_quote(customer_id: str, credit_id: str) -> dict:
    with _connect() as conn:
        c = _credit(conn, customer_id, credit_id)
        acct = _account(conn, customer_id)
    if c["status"] != "active":
        raise BankError("Creditul nu este activ.")
    principal = banking.remaining_principal(c["amount"], c["months"], c["rate"], c["paid_installments"])
    fee = round(principal * banking.EARLY_REPAYMENT_FEE, 2)
    return {
        "principal": principal, "fee": fee, "total": round(principal + fee, 2), "fee_percent": banking.EARLY_REPAYMENT_FEE * 100,
        "paid_installments": c["paid_installments"], "months": c["months"], "balance": acct["balance"],
        "note": "Dobânda se plătește doar până la ultima rată achitată.",
    }


def close_credit(customer_id: str, credit_id: str) -> dict:
    quote = early_quote(customer_id, credit_id)
    with _connect() as conn:
        c = _credit(conn, customer_id, credit_id)
        acct = _account(conn, customer_id)
        _post(conn, acct, -quote["total"], "early_repayment", f"Achitare anticipată credit {c['amount']:,.0f} MDL (principal {quote['principal']:,.2f} + comision {quote['fee']:,.2f})")
        conn.execute("UPDATE bank_credits SET status = 'closed', closed_at = ? WHERE id = ?", (_iso(_now()), credit_id))
    return quote


# ---- deposits ----
def open_deposit(customer_id: str, amount: int, months: int) -> None:
    rate = banking.DEPOSIT_RATES.get(months)
    if rate is None:
        raise BankError("Alege 3, 6 sau 12 luni.", 422)
    with _connect() as conn:
        _need_profile(conn, customer_id)
        _post(conn, _account(conn, customer_id), -amount, "deposit_open", f"Depozit Tezaur {amount:,.0f} MDL, {months} luni, {rate}%")
        conn.execute(
            "INSERT INTO bank_deposits (id, customer_id, amount, months, rate, status, paid_months, created_at) VALUES (?, ?, ?, ?, ?, 'active', 0, ?)",
            (str(uuid.uuid4()), customer_id, amount, months, rate, _iso(_now())),
        )


def _deposit(conn, customer_id: str, deposit_id: str) -> dict:
    row = conn.execute("SELECT * FROM bank_deposits WHERE id = ? AND customer_id = ?", (deposit_id, customer_id)).fetchone()
    if not row:
        raise BankError("Depozitul nu a fost găsit.", 404)
    if row["status"] != "active":
        raise BankError("Depozitul nu este activ.")
    return dict(row)


def deposit_interest(customer_id: str, deposit_id: str) -> None:
    """Demo clock: one month passes and the interest is paid into the account. The last month also returns the money."""
    with _connect() as conn:
        d = _deposit(conn, customer_id, deposit_id)
        acct = _account(conn, customer_id)
        n = d["paid_months"] + 1
        interest = round(d["amount"] * d["rate"] / 100 / 12, 2)
        _post(conn, acct, interest, "interest", f"Dobândă depozit, luna {n}/{d['months']}")
        done = n >= d["months"]
        if done:
            _post(conn, acct, d["amount"], "deposit_close", f"Depozit {d['amount']:,.0f} MDL ajuns la scadență")
        conn.execute(
            "UPDATE bank_deposits SET paid_months = ?, status = ?, closed_at = ? WHERE id = ?",
            (n, "matured" if done else "active", _iso(_now()) if done else None, deposit_id),
        )


def close_deposit(customer_id: str, deposit_id: str) -> None:
    """Early withdrawal: the money comes back, interest already paid is kept, the rest is lost."""
    with _connect() as conn:
        d = _deposit(conn, customer_id, deposit_id)
        _post(conn, _account(conn, customer_id), d["amount"], "deposit_close", f"Retragere anticipată depozit {d['amount']:,.0f} MDL")
        conn.execute("UPDATE bank_deposits SET status = 'closed', closed_at = ? WHERE id = ?", (_iso(_now()), deposit_id))


# ---- payments ----
def transfer(customer_id: str, customer_name: str, iban: str, amount: int, description: str) -> dict:
    iban = "".join(iban.split()).upper()
    try:
        valid = len(iban) == 24 and iban.startswith("MD") and banking.iban_is_valid(iban)
    except ValueError:
        valid = False
    if not valid:
        raise BankError("IBAN invalid. Un IBAN moldovenesc are 24 de caractere, de exemplu MD18NB…", 422)
    with _connect() as conn:
        _need_profile(conn, customer_id)
        sender = _account(conn, customer_id)
        if iban == sender["iban"]:
            raise BankError("Nu poți trimite bani în propriul cont.", 422)
        target = conn.execute("SELECT * FROM bank_accounts WHERE iban = ?", (iban,)).fetchone()
        fee = 0.0 if target else banking.EXTERNAL_TRANSFER_FEE
        note = (description or "").strip()[:60]
        _post(conn, sender, -amount, "transfer_out", f"Transfer către {iban[:4]}…{iban[-4:]}" + (f" ({note})" if note else ""))
        if fee:
            _post(conn, sender, -fee, "fee", "Comision transfer către altă bancă")
        if target:
            _post(conn, dict(target), amount, "transfer_in", f"Transfer de la {banking.card_holder(customer_name).title()}" + (f" ({note})" if note else ""))
    return {"amount": amount, "fee": fee, "internal": target is not None}


# ---- SMS confirmation codes (demo: the "SMS" is returned to the page and shown as a banner) ----
OTP_ACTIONS = {
    "transfer": "transferul", "credit_accept": "acceptarea creditului", "credit_close": "închiderea creditului",
    "deposit_open": "deschiderea depozitului", "card_activate": "activarea cardului", "card_limit": "creșterea limitei cardului",
    "exchange": "schimbul valutar", "bill": "plata facturii", "profile_phone": "schimbarea numărului de telefon",
}
OTP_MINUTES = 5
OTP_MAX_ATTEMPTS = 3


def _params_hash(action: str, params: dict) -> str:
    return hashlib.sha256(json.dumps({"a": action, **params}, sort_keys=True).encode()).hexdigest()


def _code_hash(otp_id: str, code: str) -> str:
    return hashlib.sha256(f"{otp_id}:{code}".encode()).hexdigest()


def start_otp(customer_id: str, action: str, params: dict) -> dict:
    if action not in OTP_ACTIONS:
        raise BankError("Operațiune necunoscută.", 422)
    with _connect() as conn:
        profile = _profile(conn, customer_id)
        if not profile:
            raise BankError("Completează mai întâi datele personale (telefon și IDNP).")
        conn.execute("UPDATE bank_otps SET used = 1 WHERE customer_id = ? AND action = ? AND used = 0", (customer_id, action))
        otp_id = str(uuid.uuid4())
        code = f"{secrets.randbelow(10**6):06d}"
        conn.execute(
            "INSERT INTO bank_otps (id, customer_id, action, params_hash, code_hash, expires_at) VALUES (?, ?, ?, ?, ?, ?)",
            (otp_id, customer_id, action, _params_hash(action, params), _code_hash(otp_id, code), _iso(_now() + timedelta(minutes=OTP_MINUTES))),
        )
    # A new number is confirmed by a code sent to that number.
    phone = str(params["phone"]) if action == "profile_phone" else profile["phone"]
    return {
        "id": otp_id, "phone": phone[:4] + "•" * max(len(phone) - 7, 2) + phone[-3:], "expires_minutes": OTP_MINUTES,
        "sms": f"Nistru Banca: codul {code} confirmă {OTP_ACTIONS[action]}. Nu îl da nimănui.",
    }


def verify_otp(customer_id: str, action: str, params: dict, otp_id: str, code: str) -> None:
    """Checks the code once. A wrong code counts as an attempt even though the request fails."""
    problem: str | None = None
    with _connect() as conn:
        row = conn.execute("SELECT * FROM bank_otps WHERE id = ? AND customer_id = ? AND action = ?", (otp_id, customer_id, action)).fetchone()
        if not row or row["used"]:
            problem = "Codul nu mai este valabil. Cere unul nou."
        elif _now() > _parse(row["expires_at"]):
            problem = "Codul a expirat. Cere unul nou."
        elif row["attempts"] >= OTP_MAX_ATTEMPTS:
            problem = "Prea multe încercări. Cere un cod nou."
        elif row["params_hash"] != _params_hash(action, params):
            problem = "Codul a fost cerut pentru altă operațiune. Cere unul nou."
        elif not secrets.compare_digest(row["code_hash"], _code_hash(otp_id, code)):
            left = OTP_MAX_ATTEMPTS - row["attempts"] - 1
            conn.execute("UPDATE bank_otps SET attempts = attempts + 1 WHERE id = ?", (otp_id,))
            problem = f"Cod greșit. Mai ai {left} încercări." if left > 0 else "Cod greșit. Cere un cod nou."
        else:
            conn.execute("UPDATE bank_otps SET used = 1 WHERE id = ?", (otp_id,))
    if problem:
        raise BankError(problem, 403)


# ---- card controls and test payments ----
def _spent_today(conn, card_id: str) -> float:
    start = _now().replace(hour=0, minute=0, second=0, microsecond=0)
    row = conn.execute(
        "SELECT COALESCE(-SUM(amount), 0) FROM bank_transactions WHERE card_id = ? AND amount < 0 AND created_at >= ?",
        (card_id, _iso(start)),
    ).fetchone()
    return round(row[0], 2)


def card_limit_of(customer_id: str, card_id: str) -> int:
    with _connect() as conn:
        return _card(conn, customer_id, card_id)["daily_limit"]


def set_card_controls(customer_id: str, card_id: str, daily_limit: int | None, online: bool | None, atm: bool | None) -> None:
    with _connect() as conn:
        card = _card(conn, customer_id, card_id)
        if _card_view(card)["status"] not in ("active", "blocked"):
            raise BankError("Setările se pot schimba după activarea cardului.")
        if daily_limit is not None:
            top = banking.MAX_DAILY_LIMIT[card["card_type"]]
            if not banking.MIN_DAILY_LIMIT <= daily_limit <= top:
                raise BankError(f"Limita zilnică poate fi între {banking.MIN_DAILY_LIMIT:,} și {top:,} MDL.", 422)
            conn.execute("UPDATE bank_cards SET daily_limit = ? WHERE id = ?", (daily_limit, card_id))
        if online is not None:
            conn.execute("UPDATE bank_cards SET online_enabled = ? WHERE id = ?", (int(online), card_id))
        if atm is not None:
            conn.execute("UPDATE bank_cards SET atm_enabled = ? WHERE id = ?", (int(atm), card_id))


def card_pay(customer_id: str, card_id: str, channel: str, merchant: str, amount: int) -> dict:
    """Simulates a purchase (pos or online) or a cash withdrawal (atm) and enforces the card's controls."""
    with _connect() as conn:
        card = _card(conn, customer_id, card_id)
        status = _card_view(card)["status"]
        if status == "blocked":
            raise BankError("Cardul este blocat. Deblochează-l ca să plătești.")
        if status != "active":
            raise BankError("Cardul nu este activ.")
        if channel == "online" and not card["online_enabled"]:
            raise BankError("Plățile online sunt dezactivate pentru acest card.")
        if channel == "atm":
            if not card["atm_enabled"]:
                raise BankError("Retragerile la bancomat sunt dezactivate pentru acest card.")
            if amount % banking.ATM_STEP or amount > banking.ATM_MAX_PER_OPERATION:
                raise BankError(f"La bancomat poți retrage până la {banking.ATM_MAX_PER_OPERATION:,} MDL, în multipli de {banking.ATM_STEP} MDL.", 422)
        elif merchant not in banking.MERCHANTS:
            raise BankError("Comerciant necunoscut.", 422)
        spent = _spent_today(conn, card_id)
        if spent + amount > card["daily_limit"]:
            raise BankError(f"Limita zilnică depășită: folosit {spent:,.0f} din {card['daily_limit']:,} MDL azi.")
        label = "Retragere numerar bancomat" if channel == "atm" else f"Plată {'online' if channel == 'online' else 'POS'} · {merchant}"
        _post(conn, _account(conn, customer_id), -amount, "atm" if channel == "atm" else "card_payment", f"{label} (•••• {card['last4']})", card_id=card_id)
        return {"spent_today": spent + amount, "daily_limit": card["daily_limit"]}


# ---- currency exchange ----
def exchange(customer_id: str, src: str, dst: str, amount: int) -> dict:
    try:
        received, rate = banking.fx_convert(src, dst, amount)
    except ValueError:
        raise BankError("Alege două valute diferite: MDL, EUR, USD sau RON.", 422)
    with _connect() as conn:
        _need_profile(conn, customer_id)
        acct = _account(conn, customer_id)
        note = f"Schimb valutar {amount:,.0f} {src} → {received:,.2f} {dst}"
        _post(conn, acct, -amount, "exchange", note, src)
        _post(conn, acct, received, "exchange", note, dst)
    return {"sold": amount, "from": src, "received": received, "to": dst, "rate": rate}


# ---- bills ----
def bill_lookup(customer_id: str, provider: str, ref: str) -> dict:
    if provider not in banking.PROVIDERS:
        raise BankError("Alege un furnizor din listă.", 422)
    if not ref.isdigit() or not 6 <= len(ref) <= 12:
        raise BankError("Codul de client are între 6 și 12 cifre.", 422)
    due = banking.bill_due(provider, ref)
    with _connect() as conn:
        paid = conn.execute(
            "SELECT 1 FROM bank_bills WHERE customer_id = ? AND provider = ? AND ref = ? AND period = ?", (customer_id, provider, ref, due["period"])
        ).fetchone()
    return {**due, "paid": paid is not None}


def pay_bill(customer_id: str, provider: str, ref: str) -> dict:
    bill = bill_lookup(customer_id, provider, ref)
    if bill["paid"]:
        raise BankError("Factura pentru această lună este deja achitată.")
    with _connect() as conn:
        _need_profile(conn, customer_id)
        _post(conn, _account(conn, customer_id), -bill["due"], "bill", f"Factură {bill['provider_name']} · {ref} · {bill['period']}")
        conn.execute(
            "INSERT INTO bank_bills (id, customer_id, provider, ref, period, amount, paid_at) VALUES (?, ?, ?, ?, ?, ?, ?)",
            (str(uuid.uuid4()), customer_id, provider, ref, bill["period"], bill["due"], _iso(_now())),
        )
    return bill


# ---- documents ----
def _customer_context(conn, customer_id: str) -> tuple[dict, dict | None, str]:
    customer = dict(conn.execute("SELECT name, email FROM customers WHERE id = ?", (customer_id,)).fetchone())
    return customer, _profile(conn, customer_id), _account(conn, customer_id)["iban"]


def contract(customer_id: str, kind: str, item_id: str) -> dict:
    with _connect() as conn:
        customer, profile, iban = _customer_context(conn, customer_id)
        if kind == "credit":
            row = _credit(conn, customer_id, item_id)
            if row["status"] in ("rejected", "declined"):
                raise BankError("Pentru o cerere respinsă nu există contract.", 404)
            return documents.credit_contract(row, customer, profile, iban)
        if kind == "card":
            return documents.card_contract(_card(conn, customer_id, item_id), customer, profile, iban)
        if kind == "deposit":
            row = conn.execute("SELECT * FROM bank_deposits WHERE id = ? AND customer_id = ?", (item_id, customer_id)).fetchone()
            if not row:
                raise BankError("Depozitul nu a fost găsit.", 404)
            return documents.deposit_contract(dict(row), customer, profile, iban)
    raise BankError("Document necunoscut.", 404)


def statement(customer_id: str, currency: str, date_from: str, date_to: str) -> dict:
    if currency not in banking.CURRENCIES:
        raise BankError("Valută necunoscută.", 422)
    try:
        start = datetime.fromisoformat(date_from).replace(tzinfo=banking.utc_now().tzinfo)
        end = datetime.fromisoformat(date_to).replace(tzinfo=banking.utc_now().tzinfo) + timedelta(days=1)
    except ValueError:
        raise BankError("Data nu este validă.", 422)
    if end <= start or (end - start).days > 366:
        raise BankError("Alege o perioadă de cel mult un an.", 422)
    with _connect() as conn:
        customer, profile, iban = _customer_context(conn, customer_id)
        acct = _account(conn, customer_id)
        before = conn.execute(
            "SELECT balance_after FROM bank_transactions WHERE account_id = ? AND currency = ? AND created_at < ? ORDER BY created_at DESC, rowid DESC LIMIT 1",
            (acct["id"], currency, _iso(start)),
        ).fetchone()
        rows = conn.execute(
            "SELECT amount, balance_after, description, created_at FROM bank_transactions WHERE account_id = ? AND currency = ? AND created_at >= ? AND created_at < ? "
            "ORDER BY created_at ASC, rowid ASC LIMIT 1000",
            (acct["id"], currency, _iso(start), _iso(end)),
        ).fetchall()
    opening = before["balance_after"] if before else 0.0
    items = [dict(r) for r in rows]
    return {
        "holder": customer["name"], "iban": iban, "currency": currency, "date_from": date_from, "date_to": date_to,
        "opening": opening, "closing": items[-1]["balance_after"] if items else opening,
        "credits": round(sum(i["amount"] for i in items if i["amount"] > 0), 2),
        "debits": round(-sum(i["amount"] for i in items if i["amount"] < 0), 2),
        "rows": items,
        "generated_at": _iso(_now()),
    }


# ---- personal data ----
DETAIL_FIELDS = ("birth_date", "citizenship", "id_doc", "city", "street", "postal_code", "employment_status", "employer", "position", "lang", "notify_sms", "notify_email")


def get_profile(customer_id: str) -> dict:
    with _connect() as conn:
        row = conn.execute("SELECT name, email FROM customers WHERE id = ?", (customer_id,)).fetchone()
        profile = _profile(conn, customer_id)
    out = {"name": row["name"], "email": row["email"], "complete": profile is not None, "phone": None, "idnp": None}
    for f in DETAIL_FIELDS:
        out[f] = None
    out.update(lang="ro", notify_sms=True, notify_email=True)
    if profile:
        out.update(phone=profile["phone"], idnp=profile["idnp_masked"])
        for f in DETAIL_FIELDS:
            out[f] = bool(profile[f]) if f.startswith("notify_") else profile[f]
    return out


def update_details(customer_id: str, name: str, fields: dict) -> None:
    with _connect() as conn:
        if not _profile(conn, customer_id):
            raise BankError("Completează mai întâi telefonul și IDNP.")
        conn.execute("UPDATE customers SET name = ? WHERE id = ?", (name.strip(), customer_id))
        for key, value in fields.items():
            if key not in DETAIL_FIELDS:
                continue
            value = int(value) if key.startswith("notify_") else (value.strip() if isinstance(value, str) and value.strip() else None)
            conn.execute(f"UPDATE customer_profiles SET {key} = ? WHERE customer_id = ?", (value, customer_id))


def change_phone(customer_id: str, phone: str) -> None:
    with _connect() as conn:
        if not _profile(conn, customer_id):
            raise BankError("Completează mai întâi telefonul și IDNP.")
        conn.execute("UPDATE customer_profiles SET phone = ? WHERE customer_id = ?", (phone, customer_id))


def change_email(customer_id: str, email: str, password: str) -> None:
    email = email.strip().lower()
    with _connect() as conn:
        row = conn.execute("SELECT password_hash FROM customers WHERE id = ?", (customer_id,)).fetchone()
        if not accounts.verify_password(password, row["password_hash"]):
            raise BankError("Parola nu este corectă.", 403)
        if conn.execute("SELECT 1 FROM customers WHERE email = ? AND id != ?", (email, customer_id)).fetchone():
            raise BankError("Există deja un cont cu acest email.")
        conn.execute("UPDATE customers SET email = ? WHERE id = ?", (email, customer_id))


def change_password(customer_id: str, current: str, new: str) -> None:
    with _connect() as conn:
        row = conn.execute("SELECT password_hash FROM customers WHERE id = ?", (customer_id,)).fetchone()
        if not accounts.verify_password(current, row["password_hash"]):
            raise BankError("Parola actuală nu este corectă.", 403)
        if accounts.verify_password(new, row["password_hash"]):
            raise BankError("Parola nouă trebuie să fie diferită de cea actuală.", 422)
        conn.execute("UPDATE customers SET password_hash = ? WHERE id = ?", (accounts.hash_password(new), customer_id))
