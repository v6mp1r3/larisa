"""Rules of the simulated Nistru Banca: IBAN, credit schedule, APR, credit decision, card details.

Nothing here moves real money. All values are demo values of a fictional bank.
"""
import random
import re
import unicodedata
from datetime import date, datetime, timedelta, timezone

from backend.accounts import _plain

# ---- cards ----
CARD_TYPES = {
    "nistru": {"name": "Card Nistru", "issue_fee": 0, "note": "Administrare gratuită, cashback local"},
    "nistru_gold": {"name": "Card Nistru Gold", "issue_fee": 150, "note": "Emitere 150 MDL, limite mai mari"},
}
BRANCHES = ["Chișinău, bd. Ștefan cel Mare", "Bălți, str. Independenței", "Orhei, str. Vasile Lupu", "Cahul, str. Ștefan cel Mare"]
MAX_ACTIVE_CARDS = 3
CARD_PRODUCTION_SECONDS = 15  # demo: a real card takes days

# ---- credits ----
BASE_RATE = 9.8  # % per year, same as "Credit Simplu" on the bank page
CREDIT_MIN, CREDIT_MAX = 1_000, 200_000
MONTHS_MIN, MONTHS_MAX = 6, 60
MIN_INCOME = 3_000
MAX_ACTIVE_CREDITS = 2
MAX_TOTAL_DEBT = 300_000
DTI_APPROVE, DTI_REVIEW_APPROVE, DTI_REJECT = 0.40, 0.45, 0.50
REVIEW_SECONDS = 30  # demo: a specialist normally needs a working day
EARLY_REPAYMENT_FEE = 0.01
# ---- deposits and payments ----
DEPOSIT_RATES = {3: 5.5, 6: 6.5, 12: 7.25}  # % per year; 12 months is "Depozit Tezaur" on the bank page
DEPOSIT_MIN, DEPOSIT_MAX = 1_000, 500_000
TRANSFER_MAX = 50_000
EXTERNAL_TRANSFER_FEE = 5.0  # to another bank; between Nistru accounts it is free
EMPLOYMENT = {"salariat": 0.0, "pensionar": 0.5, "antreprenor": 1.0, "fara_venit": None}


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


def add_months(d: datetime, n: int) -> datetime:
    month = d.month - 1 + n
    year = d.year + month // 12
    month = month % 12 + 1
    day = min(d.day, [31, 29 if year % 4 == 0 and (year % 100 or year % 400 == 0) else 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31][month - 1])
    return d.replace(year=year, month=month, day=day)


# ---- IBAN (Moldova: MD + 2 check digits + 2 letters + 18 digits) ----
def make_iban() -> str:
    bban = "NB" + "".join(random.choice("0123456789") for _ in range(18))
    digits = "".join(str(int(c, 36)) for c in bban + "MD00")
    check = 98 - int(digits) % 97
    return f"MD{check:02d}{bban}"


def iban_is_valid(iban: str) -> bool:
    moved = iban[4:] + iban[:4]
    return int("".join(str(int(c, 36)) for c in moved)) % 97 == 1


# ---- people and cards ----
def card_holder(name: str) -> str:
    plain = unicodedata.normalize("NFD", name)
    plain = "".join(c for c in plain if unicodedata.category(c) != "Mn")
    return re.sub(r"[^A-Za-z '-]", "", plain).upper().strip()[:26]


def new_card_details() -> dict:
    today = date.today()
    return {"last4": f"{random.randint(0, 9999):04d}", "expires": f"{today.month:02d}/{(today.year + 4) % 100:02d}"}


# ---- credit maths ----
def rate_for(months: int, employment: str) -> float:
    return round(BASE_RATE + (1.2 if months > 36 else 0.0) + (EMPLOYMENT.get(employment) or 0.0), 2)


def origination_fee(amount: float) -> float:
    return float(max(100, round(amount * 0.01)))


def monthly_payment(amount: float, months: int, rate: float) -> float:
    r = rate / 100 / 12
    return round(amount * r / (1 - (1 + r) ** -months), 2)


def schedule(amount: float, months: int, rate: float) -> list[dict]:
    """Month-by-month table. The last row clears the rounding."""
    r = rate / 100 / 12
    pay = monthly_payment(amount, months, rate)
    balance, rows = float(amount), []
    for n in range(1, months + 1):
        interest = round(balance * r, 2)
        principal = round(balance, 2) if n == months else round(pay - interest, 2)
        payment = round(principal + interest, 2)
        balance = round(balance - principal, 2)
        rows.append({"n": n, "payment": payment, "principal": principal, "interest": interest, "balance": max(balance, 0.0)})
    return rows


def remaining_principal(amount: float, months: int, rate: float, paid: int) -> float:
    if paid <= 0:
        return round(float(amount), 2)
    if paid >= months:
        return 0.0
    return schedule(amount, months, rate)[paid - 1]["balance"]


def apr(amount: float, months: int, rate: float, fee: float) -> float:
    """Annual percentage rate (DAE): the yearly rate that makes the money received equal the payments made."""
    pay = monthly_payment(amount, months, rate)
    received = amount - fee

    def present(m: float) -> float:
        return sum(pay / (1 + m) ** n for n in range(1, months + 1))

    lo, hi = 0.0, 1.0
    for _ in range(80):
        mid = (lo + hi) / 2
        lo, hi = (mid, hi) if present(mid) > received else (lo, mid)
    return round(((1 + lo) ** 12 - 1) * 100, 2)


def decide_credit(amount: float, months: int, income: float, employment: str, obligations: float, existing_payments: float) -> dict:
    """Returns {status, reason, rate, payment, fee, apr, dti}. status: approved, in_review or rejected."""
    rate = rate_for(months, employment)
    pay = monthly_payment(amount, months, rate)
    fee = origination_fee(amount)
    out = {"rate": rate, "payment": pay, "fee": fee, "apr": apr(amount, months, rate, fee), "dti": 0.0}
    if EMPLOYMENT.get(employment, None) is None:
        return {**out, "status": "rejected", "reason": "Fără venit dovedit."}
    if income < MIN_INCOME:
        return {**out, "status": "rejected", "reason": f"Venit sub minimul de {MIN_INCOME:,} MDL."}
    dti = round((obligations + existing_payments + pay) / income, 3)
    out["dti"] = dti
    pct = round(dti * 100)
    if dti <= DTI_APPROVE:
        return {**out, "status": "approved", "reason": f"Îndatorare {pct}%, în limită."}
    if dti <= DTI_REJECT:
        return {**out, "status": "in_review", "reason": f"Îndatorare {pct}%, la limită. Cererea e la un specialist."}
    return {**out, "status": "rejected", "reason": f"Îndatorare {pct}%, peste limita de {round(DTI_REJECT * 100)}%. Încearcă o sumă mai mică."}


def review_outcome(dti: float) -> str:
    return "approved" if dti <= DTI_REVIEW_APPROVE else "rejected"


# ---- what Larisa should offer a signed-in customer ----
_CLOSE = ("inchid", "achit", "rambursez", "sting", "закр", "погас", "выплат")
_OPEN = ("deschid", "deschiz", "emit", "solicit", "comand", "nou", "vreau", "doresc", "откр", "оформ",
         "заказ", "выпуст", "нов", "взять", "хочу", "подат", "заяв")
_BLOCK = ("bloc", "заблок")


def banking_hint(department: str | None, text: str) -> str | None:
    """Which simulated action fits this message: card_open, credit_open, credit_close, or None."""
    t = _plain(text)
    if department == "CREDIT":
        if any(s in t for s in _CLOSE):
            return "credit_close"
        if any(s in t for s in _OPEN):
            return "credit_open"
    if department == "CARD" and any(s in t for s in _OPEN) and not any(s in t for s in _BLOCK):
        return "card_open"
    if department == "ACCOUNT" and any(s in t for s in ("depozit", "вклад", "депозит")) and any(s in t for s in _OPEN):
        return "deposit_open"
    if department == "TRANSFER" and any(s in t for s in ("trimit", "platesc", "перев", "оплат", "отправ")):
        return "payment"
    return None
