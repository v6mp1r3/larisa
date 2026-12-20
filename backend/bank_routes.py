"""HTTP endpoints of the simulated bank. All of them need a signed-in customer."""
import re
from typing import Callable, Literal

from fastapi import APIRouter, Cookie, HTTPException
from pydantic import BaseModel, Field

from backend import bankdb, banking
from backend.bankdb import BankError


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


class TransferRequest(BaseModel):
    iban: str = Field(..., min_length=15, max_length=40)
    amount: int = Field(..., ge=1, le=banking.TRANSFER_MAX)
    description: str = Field("", max_length=60)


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
    def activate(card_id: str, p: PinRequest, account_token: str | None = Cookie(default=None, alias=cookie_name)):
        c = who(account_token)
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
    def accept(credit_id: str, account_token: str | None = Cookie(default=None, alias=cookie_name)):
        c = who(account_token)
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
    def close(credit_id: str, account_token: str | None = Cookie(default=None, alias=cookie_name)):
        c = who(account_token)
        return guard(lambda: bankdb.close_credit(c["id"], credit_id))

    @router.post("/deposits")
    def open_deposit(p: DepositOpenRequest, account_token: str | None = Cookie(default=None, alias=cookie_name)):
        c = who(account_token)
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
        return guard(lambda: bankdb.transfer(c["id"], c["name"], p.iban, p.amount, p.description))

    return router
