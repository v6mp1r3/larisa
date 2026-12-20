"""HTTP endpoints of the simulated bank. All of them need a signed-in customer."""
import re
from datetime import date
from typing import Callable, Literal

from fastapi import APIRouter, Cookie, HTTPException
from pydantic import BaseModel, Field, field_validator

from backend import bankdb, banking
from backend.bankdb import BankError


class Otp(BaseModel):
    id: str = Field(..., max_length=64)
    code: str = Field(..., pattern=r"^\d{6}$")


class OtpStart(BaseModel):
    action: Literal["transfer", "credit_accept", "credit_close", "deposit_open", "card_activate", "card_limit", "exchange", "bill", "profile_phone"]
    params: dict = Field(default_factory=dict)


class DetailsRequest(BaseModel):
    name: str = Field(..., min_length=2, max_length=80)
    birth_date: date | None = None
    citizenship: Literal["Republica Moldova", "România", "Ucraina", "Altă"] | None = None
    id_doc: str | None = Field(None, pattern=r"^[A-Z]{1,2}\d{7,8}$")
    city: str | None = Field(None, max_length=60)
    street: str | None = Field(None, max_length=80)
    postal_code: str | None = Field(None, pattern=r"^(MD-?)?\d{4}$")
    employment_status: Literal["salariat", "pensionar", "antreprenor", "student", "fara_venit"] | None = None
    employer: str | None = Field(None, max_length=80)
    position: str | None = Field(None, max_length=60)
    lang: Literal["ro", "ru"] = "ro"
    notify_sms: bool = True
    notify_email: bool = True

    @field_validator("birth_date")
    @classmethod
    def adult(cls, v: date | None) -> date | None:
        if v is not None:
            age = (date.today() - v).days / 365.25
            if not 18 <= age <= 120:
                raise ValueError("age")
        return v


class PhoneChange(BaseModel):
    phone: str = Field(..., pattern=r"^\+?\d{8,15}$")
    otp: Otp | None = None


class EmailChange(BaseModel):
    email: str = Field(..., min_length=5, max_length=160, pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
    password: str = Field(..., min_length=1, max_length=128)


class PasswordChange(BaseModel):
    current: str = Field(..., min_length=1, max_length=128)
    new: str = Field(..., min_length=8, max_length=128)


class ProfileRequest(BaseModel):
    phone: str = Field(..., pattern=r"^\+?\d{8,15}$")
    idnp: str = Field(..., pattern=r"^\d{13}$")


class DepositRequest(BaseModel):
    amount: int = Field(..., ge=100, le=100_000)


class CardRequest(BaseModel):
    card_type: Literal["nistru", "nistru_gold"]
    branch: str = Field(..., max_length=80)


class PinRequest(BaseModel):
    pin: str = Field(..., pattern=r"^\d{4}$")


class DepositOpenRequest(BaseModel):
    amount: int = Field(..., ge=banking.DEPOSIT_MIN, le=banking.DEPOSIT_MAX)
    months: Literal[3, 6, 12]
    otp: Otp | None = None


class TransferRequest(BaseModel):
    iban: str = Field(..., min_length=15, max_length=40)
    amount: int = Field(..., ge=1, le=banking.TRANSFER_MAX)
    description: str = Field("", max_length=60)
    otp: Otp | None = None


class OtpOnly(BaseModel):
    otp: Otp | None = None


class PinRequestOtp(BaseModel):
    pin: str = Field(..., pattern=r"^\d{4}$")
    otp: Otp | None = None


class CardControls(BaseModel):
    daily_limit: int | None = Field(None, ge=1, le=1_000_000)
    online: bool | None = None
    atm: bool | None = None
    otp: Otp | None = None


class CardPay(BaseModel):
    channel: Literal["pos", "online", "atm"]
    merchant: str = Field("", max_length=60)
    amount: int = Field(..., ge=1, le=100_000)


class ExchangeRequest(BaseModel):
    sell: Literal["MDL", "EUR", "USD", "RON"]
    buy: Literal["MDL", "EUR", "USD", "RON"]
    amount: int = Field(..., ge=1, le=1_000_000)
    otp: Otp | None = None


class BillRequest(BaseModel):
    provider: Literal["energie", "gaz", "apa", "internet"]
    ref: str = Field(..., pattern=r"^\d{6,12}$")
    otp: Otp | None = None


class CreditRequest(BaseModel):
    amount: int = Field(..., ge=banking.CREDIT_MIN, le=banking.CREDIT_MAX)
    months: int = Field(..., ge=banking.MONTHS_MIN, le=banking.MONTHS_MAX)
    income: int = Field(..., ge=0, le=1_000_000)
    employment: Literal["salariat", "pensionar", "antreprenor", "fara_venit"]
    obligations: int = Field(0, ge=0, le=1_000_000)
    purpose: Literal["consum", "renovare", "auto", "educatie", "altele"]


def make_router(current_customer: Callable[[str | None], dict | None], cookie_name: str) -> APIRouter:
    router = APIRouter(prefix="/api/customer")

    def who(account_token: str | None) -> dict:
        customer = current_customer(account_token)
        if not customer:
            raise HTTPException(status_code=401, detail="Autentifică-te ca să folosești contul.")
        return customer

    def confirm(customer: dict, action: str, params: dict, otp: Otp | None) -> None:
        """Money operations need the SMS code that was asked for exactly these values."""
        if otp is None:
            raise HTTPException(status_code=428, detail="Confirmă cu codul primit prin SMS.")
        guard(lambda: bankdb.verify_otp(customer["id"], action, params, otp.id, otp.code))

    def guard(fn):
        try:
            return fn()
        except BankError as exc:
            raise HTTPException(status_code=exc.status, detail=exc.message) from exc

    @router.get("/bank")
    def overview(account_token: str | None = Cookie(default=None, alias=cookie_name)):
        c = who(account_token)
        return bankdb.overview(c["id"])

    @router.post("/profile")
    def profile(p: ProfileRequest, account_token: str | None = Cookie(default=None, alias=cookie_name)):
        c = who(account_token)
        bankdb.save_profile(c["id"], p.phone, p.idnp)
        return {"ok": True}

    @router.get("/profile")
    def get_profile(account_token: str | None = Cookie(default=None, alias=cookie_name)):
        c = who(account_token)
        return bankdb.get_profile(c["id"])

    @router.put("/profile")
    def update_profile(p: DetailsRequest, account_token: str | None = Cookie(default=None, alias=cookie_name)):
        c = who(account_token)
        data = p.model_dump(mode="json")
        guard(lambda: bankdb.update_details(c["id"], data.pop("name"), data))
        return bankdb.get_profile(c["id"])

    @router.post("/profile/phone")
    def change_phone(p: PhoneChange, account_token: str | None = Cookie(default=None, alias=cookie_name)):
        c = who(account_token)
        confirm(c, "profile_phone", {"phone": p.phone}, p.otp)
        guard(lambda: bankdb.change_phone(c["id"], p.phone))
        return bankdb.get_profile(c["id"])

    @router.post("/profile/email")
    def change_email(p: EmailChange, account_token: str | None = Cookie(default=None, alias=cookie_name)):
        c = who(account_token)
        guard(lambda: bankdb.change_email(c["id"], p.email, p.password))
        return bankdb.get_profile(c["id"])

    @router.post("/profile/password")
    def change_password(p: PasswordChange, account_token: str | None = Cookie(default=None, alias=cookie_name)):
        c = who(account_token)
        guard(lambda: bankdb.change_password(c["id"], p.current, p.new))
        return {"ok": True}

    @router.post("/account/deposit")
    def deposit(p: DepositRequest, account_token: str | None = Cookie(default=None, alias=cookie_name)):
        c = who(account_token)
        guard(lambda: bankdb.deposit(c["id"], p.amount))
        return {"ok": True}

    @router.post("/cards")
    def request_card(p: CardRequest, account_token: str | None = Cookie(default=None, alias=cookie_name)):
        c = who(account_token)
        guard(lambda: bankdb.request_card(c["id"], c["name"], p.card_type, p.branch))
        return {"ok": True}

    @router.post("/cards/{card_id}/activate")
    def activate(card_id: str, p: PinRequestOtp, account_token: str | None = Cookie(default=None, alias=cookie_name)):
        c = who(account_token)
        confirm(c, "card_activate", {"card_id": card_id}, p.otp)
        guard(lambda: bankdb.activate_card(c["id"], card_id, p.pin))
        return {"ok": True}

    @router.post("/cards/{card_id}/block")
    def block(card_id: str, account_token: str | None = Cookie(default=None, alias=cookie_name)):
        c = who(account_token)
        guard(lambda: bankdb.set_card_blocked(c["id"], card_id, True))
        return {"ok": True}

    @router.post("/cards/{card_id}/unblock")
    def unblock(card_id: str, account_token: str | None = Cookie(default=None, alias=cookie_name)):
        c = who(account_token)
        guard(lambda: bankdb.set_card_blocked(c["id"], card_id, False))
        return {"ok": True}

    @router.post("/credits/apply")
    def apply(p: CreditRequest, account_token: str | None = Cookie(default=None, alias=cookie_name)):
        c = who(account_token)
        return guard(lambda: bankdb.apply_credit(c["id"], p.amount, p.months, p.income, p.employment, p.obligations, p.purpose))

    @router.post("/credits/{credit_id}/accept")
    def accept(credit_id: str, p: OtpOnly, account_token: str | None = Cookie(default=None, alias=cookie_name)):
        c = who(account_token)
        confirm(c, "credit_accept", {"credit_id": credit_id}, p.otp)
        guard(lambda: bankdb.accept_credit(c["id"], credit_id))
        return {"ok": True}

    @router.post("/credits/{credit_id}/decline")
    def decline(credit_id: str, account_token: str | None = Cookie(default=None, alias=cookie_name)):
        c = who(account_token)
        guard(lambda: bankdb.decline_credit(c["id"], credit_id))
        return {"ok": True}

    @router.get("/credits/{credit_id}/schedule")
    def schedule(credit_id: str, account_token: str | None = Cookie(default=None, alias=cookie_name)):
        c = who(account_token)
        return guard(lambda: bankdb.credit_schedule(c["id"], credit_id))

    @router.post("/credits/{credit_id}/pay-installment")
    def pay(credit_id: str, account_token: str | None = Cookie(default=None, alias=cookie_name)):
        c = who(account_token)
        guard(lambda: bankdb.pay_installment(c["id"], credit_id))
        return {"ok": True}

    @router.get("/credits/{credit_id}/early-quote")
    def quote(credit_id: str, account_token: str | None = Cookie(default=None, alias=cookie_name)):
        c = who(account_token)
        return guard(lambda: bankdb.early_quote(c["id"], credit_id))

    @router.post("/credits/{credit_id}/close")
    def close(credit_id: str, p: OtpOnly, account_token: str | None = Cookie(default=None, alias=cookie_name)):
        c = who(account_token)
        confirm(c, "credit_close", {"credit_id": credit_id}, p.otp)
        return guard(lambda: bankdb.close_credit(c["id"], credit_id))

    @router.post("/deposits")
    def open_deposit(p: DepositOpenRequest, account_token: str | None = Cookie(default=None, alias=cookie_name)):
        c = who(account_token)
        confirm(c, "deposit_open", {"amount": p.amount, "months": p.months}, p.otp)
        guard(lambda: bankdb.open_deposit(c["id"], p.amount, p.months))
        return {"ok": True}

    @router.post("/deposits/{deposit_id}/interest")
    def deposit_interest(deposit_id: str, account_token: str | None = Cookie(default=None, alias=cookie_name)):
        c = who(account_token)
        guard(lambda: bankdb.deposit_interest(c["id"], deposit_id))
        return {"ok": True}

    @router.post("/deposits/{deposit_id}/close")
    def close_deposit(deposit_id: str, account_token: str | None = Cookie(default=None, alias=cookie_name)):
        c = who(account_token)
        guard(lambda: bankdb.close_deposit(c["id"], deposit_id))
        return {"ok": True}

    @router.post("/transfer")
    def transfer(p: TransferRequest, account_token: str | None = Cookie(default=None, alias=cookie_name)):
        c = who(account_token)
        confirm(c, "transfer", {"iban": "".join(p.iban.split()).upper(), "amount": p.amount}, p.otp)
        return guard(lambda: bankdb.transfer(c["id"], c["name"], p.iban, p.amount, p.description))

    @router.post("/otp")
    def otp_start(p: OtpStart, account_token: str | None = Cookie(default=None, alias=cookie_name)):
        c = who(account_token)
        return guard(lambda: bankdb.start_otp(c["id"], p.action, p.params))

    @router.post("/cards/{card_id}/controls")
    def card_controls(card_id: str, p: CardControls, account_token: str | None = Cookie(default=None, alias=cookie_name)):
        c = who(account_token)
        if p.daily_limit is not None and p.daily_limit > guard(lambda: bankdb.card_limit_of(c["id"], card_id)):
            confirm(c, "card_limit", {"card_id": card_id, "daily_limit": p.daily_limit}, p.otp)
        guard(lambda: bankdb.set_card_controls(c["id"], card_id, p.daily_limit, p.online, p.atm))
        return {"ok": True}

    @router.post("/cards/{card_id}/pay")
    def card_pay(card_id: str, p: CardPay, account_token: str | None = Cookie(default=None, alias=cookie_name)):
        c = who(account_token)
        return guard(lambda: bankdb.card_pay(c["id"], card_id, p.channel, p.merchant, p.amount))

    @router.post("/exchange")
    def exchange(p: ExchangeRequest, account_token: str | None = Cookie(default=None, alias=cookie_name)):
        c = who(account_token)
        confirm(c, "exchange", {"from": p.sell, "to": p.buy, "amount": p.amount}, p.otp)
        return guard(lambda: bankdb.exchange(c["id"], p.sell, p.buy, p.amount))

    @router.get("/bills/lookup")
    def bill_lookup(provider: str, ref: str, account_token: str | None = Cookie(default=None, alias=cookie_name)):
        c = who(account_token)
        return guard(lambda: bankdb.bill_lookup(c["id"], provider, ref))

    @router.post("/bills/pay")
    def bill_pay(p: BillRequest, account_token: str | None = Cookie(default=None, alias=cookie_name)):
        c = who(account_token)
        confirm(c, "bill", {"provider": p.provider, "ref": p.ref}, p.otp)
        return guard(lambda: bankdb.pay_bill(c["id"], p.provider, p.ref))

    @router.get("/contracts/{kind}/{item_id}")
    def get_contract(kind: str, item_id: str, account_token: str | None = Cookie(default=None, alias=cookie_name)):
        c = who(account_token)
        return guard(lambda: bankdb.contract(c["id"], kind, item_id))

    @router.get("/statement")
    def statement(
        currency: str = "MDL",
        date_from: str = "",
        date_to: str = "",
        account_token: str | None = Cookie(default=None, alias=cookie_name),
    ):
        c = who(account_token)
        return guard(lambda: bankdb.statement(c["id"], currency, date_from, date_to))

    return router
