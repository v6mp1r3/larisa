"""Storage and rules for the simulated bank: account, transactions, cards, credits.

Every public function runs in one database transaction and raises BankError with a message
that is safe to show the customer.
"""
import hashlib
import secrets
import uuid
from datetime import datetime, timedelta

from backend import banking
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


def _post(conn, acct: dict, amount: float, kind: str, description: str) -> None:
    """Adds money (positive) or takes it (negative). Refuses to go below zero."""
    new_balance = round(acct["balance"] + amount, 2)
    if new_balance < 0:
        raise BankError(
            f"Sold insuficient: ai {acct['balance']:,.2f} MDL, operațiunea cere {abs(amount):,.2f} MDL. Alimentează contul și încearcă din nou."
        )
    conn.execute("UPDATE bank_accounts SET balance = ? WHERE id = ?", (new_balance, acct["id"]))
    conn.execute(
        "INSERT INTO bank_transactions (id, account_id, kind, amount, balance_after, description, created_at) VALUES (?, ?, ?, ?, ?, ?, ?)",
        (str(uuid.uuid4()), acct["id"], kind, amount, new_balance, description, _iso(_now())),
    )
    acct["balance"] = new_balance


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
            "SELECT kind, amount, balance_after, description, created_at FROM bank_transactions WHERE account_id = ? ORDER BY created_at DESC, rowid DESC LIMIT 15",
            (acct["id"],),
        ).fetchall()
        cards = conn.execute("SELECT * FROM bank_cards WHERE customer_id = ? ORDER BY created_at DESC", (customer_id,)).fetchall()
        credits = conn.execute("SELECT * FROM bank_credits WHERE customer_id = ? ORDER BY created_at DESC", (customer_id,)).fetchall()
        deposits = conn.execute("SELECT * FROM bank_deposits WHERE customer_id = ? ORDER BY created_at DESC", (customer_id,)).fetchall()
        profile = _profile(conn, customer_id)
    return {
        "profile": {"complete": profile is not None, "phone": profile["phone"] if profile else None, "idnp": profile["idnp_masked"] if profile else None},
        "account": {"iban": acct["iban"], "balance": acct["balance"], "currency": "MDL"},
        "transactions": [dict(t) for t in txs],
        "cards": [_card_view(dict(c)) for c in cards],
        "credits": [_credit_view(dict(c)) for c in credits],
        "deposits": [_deposit_view(dict(d)) for d in deposits],
        "limits": {"branches": banking.BRANCHES},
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
            "INSERT INTO bank_cards (id, customer_id, card_type, holder, last4, expires, branch, status, pin_hash, created_at, ready_at) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, 'requested', NULL, ?, ?)",
            (str(uuid.uuid4()), customer_id, card_type, banking.card_holder(customer_name), d["last4"], d["expires"], branch,
             _iso(now), _iso(now + timedelta(seconds=banking.CARD_PRODUCTION_SECONDS))),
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
