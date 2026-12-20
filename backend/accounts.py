"""Customer accounts: password hashing and the rule for which requests need an account.

Anyone may ask simple questions. A request that asks the bank to DO something (open a card, block it,
order a credit, make a transfer) needs a signed-in customer. Fraud alerts and handover to a person are
never locked behind a login.
"""
import hashlib
import hmac
import secrets
import unicodedata

# Departments where an action can happen. APP, NONE, FRAUD and HUMAN are always open.
ACCOUNT_DEPARTMENTS = {"CARD", "CREDIT", "TRANSFER", "ACCOUNT"}

# Stems of "I want to open / order / block / send / pay" in Romanian (without diacritics) and Russian.
_ACTION_STEMS = (
    "deschid", "deschiz", "emit", "solicit", "comand", "blochez", "blocheaz", "deblochez", "activez",
    "inchid", "sistez", "retrag", "trimit", "platesc", "achit", "rambursez", "efectuez",
    "card nou", "cont nou", "credit nou", "depozit nou",
    "откр", "оформ", "заказ", "заблок", "разблок", "активир", "закр", "перевед", "перевест",
    "отправ", "оплат", "выпуст", "подат", "заяв", "снять", "нов карт", "нов кредит", "нов счет",
)


def _plain(text: str) -> str:
    decomposed = unicodedata.normalize("NFD", text.lower())
    return "".join(c for c in decomposed if unicodedata.category(c) != "Mn" or c == "̆")


def needs_account(department: str | None, action: str | None, fraud_flag: bool, text: str) -> bool:
    """True when this message is a request for an action that only a signed-in customer may make."""
    if fraud_flag or action != "auto" or department not in ACCOUNT_DEPARTMENTS:
        return False
    t = _plain(text)
    return any(stem in t for stem in _ACTION_STEMS)


LOGIN_REQUIRED_REPLY = (
    "Pentru această acțiune am nevoie de un cont Nistru Banca, ca să știm cine face cererea. "
    "Autentifică-te sau creează un cont (buton mai jos), apoi trimite din nou mesajul. "
    "Pentru întrebări simple nu ai nevoie de cont."
)


def hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    digest = hashlib.scrypt(password.encode("utf-8"), salt=salt, n=2**14, r=8, p=1, dklen=32)
    return f"scrypt${salt.hex()}${digest.hex()}"


def verify_password(password: str, stored: str) -> bool:
    try:
        scheme, salt_hex, digest_hex = stored.split("$")
        if scheme != "scrypt":
            return False
        digest = hashlib.scrypt(
            password.encode("utf-8"), salt=bytes.fromhex(salt_hex), n=2**14, r=8, p=1, dklen=32
        )
        return hmac.compare_digest(digest.hex(), digest_hex)
    except (ValueError, TypeError):
        return False
