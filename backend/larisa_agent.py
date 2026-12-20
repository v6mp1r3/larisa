"""Larisa does a bank request for the customer, in the chat, when the customer asks her to.

When a signed-in customer asks for a bank service (open a card, a credit, a deposit, send money, pay a bill,
exchange money, close a credit), Larisa first offers two ways:
  instructions  -> she explains the steps and the customer does the request alone
  Larisa does it -> she asks for the details one by one, shows a summary, asks the SMS code, and does it

Everything runs on the same simulated bank as the "Contul meu" page, with the same rules and the same SMS confirmation.
The flow remembers where it is in a small state (a dict) that is kept with the chat. Nothing here is real money.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

from backend import bankdb, banking
from backend.accounts import _plain
from backend.bankdb import BankError

INSTRUCTIONS = "Vreau doar instrucțiuni"
DO_IT = "Fă tu solicitarea, Larisa"
YES = "Da, confirm"
NO = "Nu, anulează"
CANCEL = "Anulează"
NEW_CODE = "Trimite alt cod"
ACCEPT = "Accept oferta"
DECLINE = "Refuz oferta"
NO_DESCRIPTION = "Fără descriere"

SERVICE_DEPARTMENT = {
    "card_open": "CARD", "credit_open": "CREDIT", "credit_close": "CREDIT",
    "deposit_open": "ACCOUNT", "payment": "TRANSFER", "bill": "TRANSFER", "exchange": "ACCOUNT",
}
# Requests with sensitive data or money that leaves the customer: Larisa prepares them, a person confirms or refuses them.
# The others (card, bill, exchange) she does at once.
NEEDS_PERSON = {"credit_open", "credit_close", "deposit_open", "payment"}

_WHAT = {
    "card_open": "ceri un card nou",
    "credit_open": "ceri un credit",
    "credit_close": "închizi creditul",
    "deposit_open": "deschizi un depozit",
    "payment": "trimiți un transfer",
    "bill": "plătești o factură",
    "exchange": "schimbi valută",
}
_STEPS = {
    "card_open": "1) Pe pagina principală, la Produse, alege Card Nistru sau Card Nistru Gold și apasă „Cere card”. "
                 "2) Alege tipul cardului și sucursala unde îl ridici. 3) Cardul e gata în câteva secunde, "
                 "iar îl activezi cu un PIN și un cod SMS din Contul meu, la Carduri.",
    "credit_open": "1) Pe pagina principală, la Produse, alege Credit Simplu și apasă „Cere credit”. "
                   "2) Alege suma și perioada, apoi completează venitul și obligațiile. "
                   "3) Primești decizia. Dacă e aprobat, accepți oferta cu un cod SMS.",
    "credit_close": "1) Intră în Contul meu, la Credite. 2) Alege creditul și apasă „Achită anticipat”. "
                    "3) Vezi suma totală cu comisionul de 1% și confirmi cu un cod SMS.",
    "deposit_open": "1) Pe pagina principală, la Produse, alege Depozit Tezaur și apasă „Deschide depozit”. "
                    "2) Alege suma și perioada (3, 6 sau 12 luni). 3) Confirmi cu un cod SMS.",
    "payment": "1) Pe pagina principală, la Servicii, alege „Transfer”. 2) Scrie IBAN-ul, suma și, dacă vrei, un mesaj. "
               "3) Confirmi cu un cod SMS. Între conturi Nistru transferul e gratuit.",
    "bill": "1) Pe pagina principală, la Servicii, alege „Plată factură”. 2) Alege furnizorul și scrie codul de client. "
            "3) Vezi suma de plată și confirmi cu un cod SMS.",
    "exchange": "1) Pe pagina principală, la Servicii, alege „Schimb valutar”. 2) Alege valutele și suma, vezi cursul. "
                "3) Confirmi cu un cod SMS.",
}
_CANCEL = re.compile(r"\b(?:anule\w*|renunt\w*|las[aă]?\s*(?:asa|balta)|stop|nu mai|отмен\w*|не надо)\b")
_YES = re.compile(r"^(?:da|ok|okay|confirm\w*|sigur|desigur|bine|perfect|hai|d[aă] confirm|да|подтвержд\w*)\b")
_NO = re.compile(r"^(?:nu|anule\w*|renunt\w*|нет)\b")
_INSTRUCTIONS = re.compile(r"instruc|singur|o fac eu|fac eu|eu (?:o |voi )|explic|cum (?:fac|se face)|сам|инструкц")
_DOIT = re.compile(r"\bf[aă][\s-]*(?:o\s*)?tu\b|\btu (?:o )?f[aă]\b|\blarisa\b|f[aă] (?:tu|pentru mine)|fa-o|fa tu|сделай|ты (?:сдела|оформи)")


@dataclass
class Turn:
    """What Larisa says next, and the state to keep for the following message (None: the flow is over)."""

    reply: str
    state: dict | None
    buttons: list[str] = field(default_factory=list)
    sms: str | None = None  # the code message, shown on the phone of the customer. Never saved in the chat.
    hint: str | None = None  # a button on the page that opens the service, for the instructions branch
    hide_input: bool = False  # the customer's message is an SMS code: it is not saved in the chat
    request: dict | None = None  # a prepared request for a person: {"service", "title", "rows", "data"}
    login_required: bool = False  # shows the sign-in button under the reply


def _money(n: float) -> str:
    return (_n(n, 2).rstrip("0").rstrip(".") if n != int(n) else _n(n)) + " MDL"


def _n(x: float, decimals: int = 0) -> str:
    """A number with spaces between thousands: 12 500 or 100.30. Only the number is touched, never the sentence."""
    return f"{x:,.{decimals}f}".replace(",", " ")


def _number(text: str) -> int | None:
    """The first whole number in the text: 5000, 5 000, 5.000."""
    m = re.search(r"\d[\d .,]*\d|\d", text)
    if not m:
        return None
    digits = re.sub(r"\D", "", m.group(0))
    return int(digits) if digits else None


def _pick(text: str, options: dict[str, str]) -> str | None:
    """options: label -> value. Matches the label exactly (a button) or by a clear word of it."""
    t = _plain(text).strip()
    for label, value in options.items():
        if t == _plain(label):
            return value
    for label, value in options.items():
        if any(len(w) >= 4 and re.search(rf"\b{re.escape(w)}", t) for w in _plain(label).split()):
            return value
    return None


# ---- the offer ----
def offer(service: str) -> Turn:
    reply = (
        f"Văd că vrei să {_WHAT[service]}. Cum preferi? Poți face singur solicitarea, iar eu îți dau doar instrucțiunile, "
        "sau o fac eu, Larisa, aici în chat, cu câteva întrebări."
    )
    return Turn(reply, {"service": service, "stage": "choose", "data": {}, "tries": 0}, [INSTRUCTIONS, DO_IT])


def _instructions(service: str) -> Turn:
    return Turn(f"Bine, iată pașii: {_STEPS[service]} Poți începe chiar acum cu butonul de mai jos.", None, hint=service)


# ---- the questions of each service ----
_CARD_TYPES = {v["name"]: k for k, v in banking.CARD_TYPES.items()}
_CITIES = {b.split(",")[0]: b for b in banking.BRANCHES}
_EMPLOYMENT = {"Salariat": "salariat", "Pensionar": "pensionar", "Antreprenor": "antreprenor", "Fără venit": "fara_venit"}
_PURPOSE = {"Consum": "consum", "Renovare": "renovare", "Auto": "auto", "Educație": "educatie", "Altele": "altele"}
_PROVIDERS = {p["name"]: k for k, p in banking.PROVIDERS.items()}
_PROVIDERS.update({p["category"]: k for k, p in banking.PROVIDERS.items()})
_CURRENCIES = {c: c for c in banking.CURRENCIES}
_CURRENCY_WORDS = {"mdl": "MDL", "lei": "MDL", "leu": "MDL", "eur": "EUR", "euro": "EUR", "usd": "USD", "dolar": "USD", "dolari": "USD", "ron": "RON"}


def _currency(text: str) -> str | None:
    for w in re.findall(r"[a-z]+", _plain(text)):
        if w in _CURRENCY_WORDS:
            return _CURRENCY_WORDS[w]
    return None


class _Retry(Exception):
    """The answer did not fit. The message says what is needed."""


def _need_int(text: str, low: int, high: int, what: str) -> int:
    n = _number(text)
    if n is None or not low <= n <= high:
        raise _Retry(f"{what} trebuie să fie între {_n(low)} și {_n(high)} MDL. Scrie o sumă, de exemplu {_n(low * 5)}.")
    return n


def _slots(service: str, data: dict) -> list[tuple[str, str, list[str]]]:
    """(key, question, buttons) of the details still missing, in order."""
    lines: list[tuple[str, str, list[str]]] = []
    if service == "card_open":
        lines = [
            ("card_type", "Ce card vrei? Card Nistru (gratuit) sau Card Nistru Gold (emitere 150 MDL, limite mai mari)?", list(_CARD_TYPES)),
            ("branch", "În ce sucursală vrei să-l ridici?", list(_CITIES)),
        ]
    elif service == "credit_open":
        lines = [
            ("amount", f"Ce sumă îți trebuie? Între {_n(banking.CREDIT_MIN)} și {_n(banking.CREDIT_MAX)} MDL.", []),
            ("months", f"Pe câte luni? Între {banking.MONTHS_MIN} și {banking.MONTHS_MAX}.", []),
            ("employment", "Care e situația ta profesională?", list(_EMPLOYMENT)),
            ("income", f"Cât câștigi lunar, în MDL? (minimum {_n(banking.MIN_INCOME)} MDL)", []),
            ("obligations", "Cât plătești lunar la alte credite? Scrie 0 dacă nu ai.", ["0"]),
            ("purpose", "Pentru ce îți trebuie creditul?", list(_PURPOSE)),
        ]
    elif service == "deposit_open":
        lines = [
            ("amount", f"Ce sumă pui în depozit? Între {_n(banking.DEPOSIT_MIN)} și {_n(banking.DEPOSIT_MAX)} MDL.", []),
            ("months", "Pe cât timp? Dobânzile sunt: 3 luni 5,5%, 6 luni 6,5%, 12 luni 7,25% pe an.", ["3 luni", "6 luni", "12 luni"]),
        ]
    elif service == "payment":
        lines = [
            ("iban", "Care e IBAN-ul destinatarului? (începe cu MD)", []),
            ("amount", f"Ce sumă trimiți? Maximum {_n(banking.TRANSFER_MAX)} MDL.", []),
            ("description", "Vrei să adaugi un mesaj pentru destinatar?", [NO_DESCRIPTION]),
        ]
    elif service == "bill":
        lines = [
            ("provider", "Ce factură plătești?", list(banking.PROVIDERS[k]["category"] for k in banking.PROVIDERS)),
            ("ref", "Care e codul de client de pe factură? (6 până la 12 cifre)", []),
        ]
    elif service == "exchange":
        lines = [
            ("sell", "Ce valută dai?", list(_CURRENCIES)),
            ("buy", "Ce valută vrei să primești?", [c for c in _CURRENCIES if c != data.get("sell")]),
            ("amount", "Ce sumă dai? Scrie un număr întreg.", []),
        ]
    return [s for s in lines if s[0] not in data]


def _store(service: str, key: str, text: str, data: dict) -> None:
    """Checks the answer and keeps it. Raises _Retry when it does not fit."""
    if key == "card_type":
        v = _pick(text, {**_CARD_TYPES, "Gold": "nistru_gold", "Standard": "nistru", "Nistru": "nistru"})
        if v is None:
            raise _Retry("Alege Card Nistru sau Card Nistru Gold.")
        data[key] = v
    elif key == "branch":
        v = _pick(text, _CITIES)
        if v is None:
            raise _Retry("Alege una dintre sucursale: " + ", ".join(_CITIES) + ".")
        data[key] = v
    elif key == "amount":
        if service == "credit_open":
            data[key] = _need_int(text, banking.CREDIT_MIN, banking.CREDIT_MAX, "Suma")
        elif service == "deposit_open":
            data[key] = _need_int(text, banking.DEPOSIT_MIN, banking.DEPOSIT_MAX, "Suma")
        elif service == "payment":
            data[key] = _need_int(text, 1, banking.TRANSFER_MAX, "Suma")
        else:
            data[key] = _need_int(text, 1, 1_000_000, "Suma")
    elif key == "months":
        n = _number(text)
        if service == "deposit_open":
            if n not in banking.DEPOSIT_RATES:
                raise _Retry("Alege 3, 6 sau 12 luni.")
        elif n is None or not banking.MONTHS_MIN <= n <= banking.MONTHS_MAX:
            raise _Retry(f"Perioada trebuie să fie între {banking.MONTHS_MIN} și {banking.MONTHS_MAX} luni.")
        data[key] = n
    elif key == "employment":
        v = _pick(text, _EMPLOYMENT)
        if v is None:
            raise _Retry("Alege: salariat, pensionar, antreprenor sau fără venit.")
        data[key] = v
    elif key == "income":
        n = _number(text)
        if n is None or not 0 <= n <= 1_000_000:
            raise _Retry("Scrie venitul lunar ca număr, de exemplu 12000.")
        data[key] = n
    elif key == "obligations":
        n = _number(text)
        if n is None or not 0 <= n <= 1_000_000:
            raise _Retry("Scrie suma lunară pe care o plătești la alte credite, sau 0.")
        data[key] = n
    elif key == "purpose":
        v = _pick(text, _PURPOSE)
        if v is None:
            raise _Retry("Alege: consum, renovare, auto, educație sau altele.")
        data[key] = v
    elif key == "iban":
        s = re.sub(r"\s", "", text.upper())
        m = re.search(r"MD\d{2}[A-Z0-9]{20}", s)
        try:
            ok = bool(m) and banking.iban_is_valid(m.group(0))
        except ValueError:
            ok = False
        if not ok:
            raise _Retry("IBAN-ul nu pare valid. Un IBAN moldovenesc are 24 de caractere și începe cu MD.")
        data[key] = m.group(0)
    elif key == "description":
        data[key] = "" if _plain(text) == _plain(NO_DESCRIPTION) else text.strip()[:60]
    elif key == "provider":
        v = _pick(text, _PROVIDERS)
        if v is None:
            raise _Retry("Alege: electricitate, gaz, apă sau internet.")
        data[key] = v
    elif key == "ref":
        digits = re.sub(r"\D", "", text)
        if not 6 <= len(digits) <= 12:
            raise _Retry("Codul de client are între 6 și 12 cifre.")
        data[key] = digits
    elif key in ("sell", "buy"):
        v = _currency(text)
        if v is None:
            raise _Retry("Alege una dintre valute: MDL, EUR, USD sau RON.")
        if key == "buy" and v == data.get("sell"):
            raise _Retry("Alege o valută diferită de cea pe care o dai.")
        data[key] = v
    elif key == "credit_id":
        data[key] = text  # chosen by the caller, not typed


def _summary(service: str, d: dict) -> str:
    if service == "card_open":
        t = banking.CARD_TYPES[d["card_type"]]
        fee = f", emitere {_money(t['issue_fee'])}" if t["issue_fee"] else ", fără comision de emitere"
        return f"Cer {t['name']}{fee}, de ridicat din {d['branch']}."
    if service == "credit_open":
        return (
            f"Cer un credit de {_money(d['amount'])} pe {d['months']} luni. Venit {_money(d['income'])} lunar "
            f"({d['employment'].replace('fara_venit', 'fără venit')}), alte plăți lunare {_money(d['obligations'])}."
        )
    if service == "credit_close":
        q = d["quote"]
        return f"Achit anticipat creditul: principal {_money(q['principal'])} + comision {_money(q['fee'])} = {_money(q['total'])}."
    if service == "deposit_open":
        rate = banking.DEPOSIT_RATES[d["months"]]
        return f"Deschid un depozit de {_money(d['amount'])} pe {d['months']} luni, cu dobândă de {rate}% pe an."
    if service == "payment":
        desc = f" Mesaj: „{d['description']}”." if d.get("description") else ""
        return f"Trimit {_money(d['amount'])} către {d['iban']}.{desc}"
    if service == "bill":
        b = d["bill"]
        return f"Plătesc factura {b['provider_name']} pentru {b['period']}: {_money(b['due'])} (cod client {b['ref']})."
    if service == "exchange":
        got, rate = banking.fx_convert(d["sell"], d["buy"], d["amount"])
        return f"Schimb {_n(d['amount'])} {d['sell']} în {d['buy']} și primești {_n(got, 2)} {d['buy']}. Curs: {rate}."
    return ""


def request_info(service: str, d: dict) -> tuple[str, list[dict]]:
    """Title and rows of a prepared request, as the operator reads them."""
    def row(label: str, value: str) -> dict:
        return {"label": label, "value": value}

    if service == "credit_open":
        employment = d["employment"].replace("fara_venit", "fără venit")
        return f"Credit {_money(d['amount'])} pe {d['months']} luni", [
            row("Sumă cerută", _money(d["amount"])), row("Termen", f"{d['months']} luni"),
            row("Situație", employment), row("Venit lunar", _money(d["income"])),
            row("Alte plăți lunare", _money(d["obligations"])), row("Scop", d["purpose"]),
        ]
    if service == "credit_close":
        q = d["quote"]
        return f"Închidere anticipată credit, {_money(q['total'])}", [
            row("Principal", _money(q["principal"])), row("Comision", _money(q["fee"])), row("Total de debitat", _money(q["total"])),
        ]
    if service == "deposit_open":
        return f"Depozit {_money(d['amount'])} pe {d['months']} luni", [
            row("Sumă", _money(d["amount"])), row("Termen", f"{d['months']} luni"),
            row("Dobândă", f"{banking.DEPOSIT_RATES[d['months']]}% pe an"),
        ]
    if service == "payment":
        rows = [row("Sumă", _money(d["amount"])), row("IBAN destinatar", d["iban"])]
        if d.get("description"):
            rows.append(row("Mesaj", d["description"]))
        return f"Transfer {_money(d['amount'])}", rows
    return service, []


def _to_person(service: str, d: dict) -> Turn:
    """The customer confirmed (and, where it applies, proved it with the SMS code). Nothing is done yet: a person decides."""
    title, rows = request_info(service, d)
    reply = (
        f"Am trimis cererea ({title}) la un operator, care o verifică și o confirmă. "
        "Nu s-a făcut încă nicio operațiune. Îți scriu aici imediat ce are un răspuns."
    )
    return Turn(reply, None, request={"service": service, "title": title, "rows": rows, "data": d})


def execute_approved(service: str, customer_id: str, customer_name: str, d: dict) -> Turn:
    """A person confirmed the request: the bank does it now. Raises BankError when the bank cannot."""
    if service == "credit_open":
        c = bankdb.apply_credit(customer_id, d["amount"], d["months"], d["income"], d["employment"], d["obligations"], d["purpose"])
        return _credit_turn(c, "Un operator a confirmat cererea ta de credit. ")
    turn = _execute(service, customer_id, customer_name, d)
    turn.reply = "Un operator a confirmat cererea ta. " + turn.reply
    return turn


_OTP = {
    "card_open": None,
    "credit_open": None,
    "credit_close": "credit_close",
    "deposit_open": "deposit_open",
    "payment": "transfer",
    "bill": "bill",
    "exchange": "exchange",
}


def _otp_params(service: str, d: dict) -> dict:
    if service == "credit_close":
        return {"credit_id": d["credit_id"]}
    if service == "deposit_open":
        return {"amount": d["amount"], "months": d["months"]}
    if service == "payment":
        return {"iban": d["iban"], "amount": d["amount"]}
    if service == "bill":
        return {"provider": d["provider"], "ref": d["ref"]}
    if service == "exchange":
        return {"from": d["sell"], "to": d["buy"], "amount": d["amount"]}
    return {}


def _send_code(customer_id: str, state: dict, action: str, params: dict, lead: str) -> Turn:
    otp = bankdb.start_otp(customer_id, action, params)
    state = {**state, "stage": "otp", "otp": {"id": otp["id"], "action": action, "params": params}, "tries": 0}
    reply = f"{lead} Ți-am trimis un cod prin SMS la {otp['phone']}. Scrie-l aici ca să confirm. Nu îl da nimănui altcuiva."
    return Turn(reply, state, [NEW_CODE, CANCEL], sms=otp["sms"])


def _credit_turn(c: dict, lead: str = "") -> Turn:
    """What the bank decided on a credit application."""
    if c["status"] == "approved":
        reply = (
            f"{lead}Vești bune: creditul e aprobat. Rata lunară: {_money(c['monthly_payment'])}, dobândă {c['rate']}% pe an, "
            f"DAE {c['apr']}%, comision de acordare {_money(c['fee'])}. Accepți oferta?"
        )
        return Turn(reply, {"service": "credit_open", "stage": "credit_offer", "data": {"credit_id": c["id"]}, "tries": 0}, [ACCEPT, DECLINE])
    if c["status"] == "in_review":
        return Turn(
            f"{lead}Cererea e în analiza băncii și durează cam 30 de secunde. "
            "Vezi rezultatul în Contul meu, la Credite, și acolo poți accepta oferta dacă e aprobată.", None)
    return Turn(f"{lead}Din păcate verificarea băncii nu a aprobat cererea. Motiv: {c.get('reason') or 'nu îndeplinește condițiile'}.", None)


def _execute(service: str, customer_id: str, customer_name: str, d: dict) -> Turn:
    """Does the request on the simulated bank and says what happened."""
    if service == "card_open":
        bankdb.request_card(customer_id, customer_name, d["card_type"], d["branch"])
        return Turn(
            "Gata, am trimis cererea de card. Cardul e pregătit în câteva secunde. "
            "Îl activezi cu un PIN și un cod SMS din Contul meu, la Carduri.", None)
    if service == "credit_open":
        return _credit_turn(bankdb.apply_credit(customer_id, d["amount"], d["months"], d["income"], d["employment"], d["obligations"], d["purpose"]))
    if service == "credit_close":
        q = bankdb.close_credit(customer_id, d["credit_id"])
        return Turn(f"Gata, creditul e închis. Am debitat {_money(q['total'])} din cont (principal {_money(q['principal'])} + comision {_money(q['fee'])}).", None)
    if service == "deposit_open":
        bankdb.open_deposit(customer_id, d["amount"], d["months"])
        return Turn(f"Gata, depozitul de {_money(d['amount'])} pe {d['months']} luni e deschis.", None)
    if service == "payment":
        r = bankdb.transfer(customer_id, customer_name, d["iban"], d["amount"], d.get("description", ""))
        fee = f" Comision: {_money(r['fee'])}." if r["fee"] else " Fără comision, e în aceeași bancă."
        return Turn(f"Gata, am trimis {_money(d['amount'])}.{fee}", None)
    if service == "bill":
        b = bankdb.pay_bill(customer_id, d["provider"], d["ref"])
        return Turn(f"Gata, factura {b['provider_name']} de {_money(b['due'])} e plătită.", None)
    if service == "exchange":
        r = bankdb.exchange(customer_id, d["sell"], d["buy"], d["amount"])
        return Turn(f"Gata, am schimbat {_n(r['sold'])} {r['from']} în {_n(r['received'], 2)} {r['to']}.", None)
    return Turn("Nu am putut face solicitarea.", None)


def _ask_next(service: str, state: dict, customer_id: str, customer_name: str) -> Turn:
    """Next missing detail, or the summary when all are known."""
    data = state["data"]
    missing = _slots(service, data)
    if missing:
        _, question, buttons = missing[0]
        return Turn(question, {**state, "stage": "collect"}, buttons)
    # all collected: look up what the summary needs
    if service == "bill" and "bill" not in data:
        bill = bankdb.bill_lookup(customer_id, data["provider"], data["ref"])
        if bill["paid"]:
            return Turn("Factura pentru luna aceasta e deja plătită. Nu mai e nimic de achitat.", None)
        data["bill"] = bill
    return Turn(
        f"{_summary(service, data)} Confirmi?",
        {**state, "stage": "confirm", "tries": 0},
        [YES, NO],
    )


def _begin(service: str, customer_id: str, customer_name: str) -> Turn:
    overview = bankdb.overview(customer_id)
    if not overview["profile"]["complete"]:
        return Turn(
            "Ca să pot face solicitarea, am nevoie de datele tale personale: telefon și IDNP. "
            "Completează-le în Contul meu și spune-mi din nou ce vrei să faci.", None)
    state = {"service": service, "stage": "collect", "data": {}, "tries": 0}
    if service == "credit_close":
        active = [c for c in overview["credits"] if c["status"] == "active"]
        if not active:
            return Turn("Nu ai niciun credit activ de închis.", None)
        if len(active) > 1:
            labels = {f"{_money(c['amount'])}, {c['months']} luni": c["id"] for c in active}
            state["data"]["options"] = labels
            return Turn("Ce credit vrei să închizi?", {**state, "stage": "pick_credit"}, list(labels))
        state["data"]["credit_id"] = active[0]["id"]
        return _after_pick(state, customer_id, customer_name)
    intro = "Bine, mă ocup eu. "
    turn = _ask_next(service, state, customer_id, customer_name)
    return Turn(intro + turn.reply, turn.state, turn.buttons)


def _after_pick(state: dict, customer_id: str, customer_name: str) -> Turn:
    state["data"].pop("options", None)
    state["data"]["quote"] = bankdb.early_quote(customer_id, state["data"]["credit_id"])
    return Turn(
        f"Bine, mă ocup eu. {_summary('credit_close', state['data'])} Confirmi?",
        {**state, "stage": "confirm", "tries": 0}, [YES, NO],
    )


SIGN_IN_FIRST = (
    "Ca să fac eu solicitarea, trebuie să fii autentificat, ca să știu al cui e contul. "
    "Autentifică-te sau creează un cont (e gratuit), apoi spune-mi din nou „Fă tu solicitarea, Larisa”. "
    "Dacă preferi, îți dau doar instrucțiunile."
)


def advance_guest(state: dict, text: str) -> Turn | None:
    """The answer of a visitor who is not signed in to "instructions, or should I do it?".

    Instructions work for everyone. For the rest the visitor is asked to sign in first. None: the message is about something else.
    """
    if state.get("stage") != "choose":
        return None
    service = state["service"]
    plain = _plain(text).strip()
    if _INSTRUCTIONS.search(plain) and not _DOIT.search(plain):
        return _instructions(service)
    if _DOIT.search(plain):
        return Turn(SIGN_IN_FIRST, {**state, "tries": 0}, [INSTRUCTIONS], login_required=True)
    if _CANCEL.search(plain) or _NO.match(plain):
        return Turn("Bine, nu fac nimic. Cu ce te mai pot ajuta?", None)
    if len(plain.split()) <= 2 and state.get("tries", 0) < 1:
        return _retry(state, "Alege una dintre variante: doar instrucțiuni, sau o fac eu.", [INSTRUCTIONS, DO_IT])
    return None


def _retry(state: dict, message: str, buttons: list[str]) -> Turn | None:
    """Same question again. After two wrong answers the flow stops, so the customer is not stuck."""
    tries = state.get("tries", 0) + 1
    if tries > 2:
        return Turn("Nu am reușit să înțeleg. Am oprit solicitarea. Spune-mi din nou ce vrei să faci, când ești gata.", None)
    return Turn(message, {**state, "tries": tries}, buttons)


# ---- one step of the conversation ----
def advance(state: dict, text: str, customer_id: str, customer_name: str) -> Turn | None:
    """Reads the customer's message in the flow. None: the message is about something else, so the flow ends and Larisa answers it normally."""
    service, stage, data = state["service"], state["stage"], state.get("data", {})
    plain = _plain(text).strip()
    try:
        if stage == "choose":
            if _INSTRUCTIONS.search(plain) and not _DOIT.search(plain):
                return _instructions(service)
            if _DOIT.search(plain):
                return _begin(service, customer_id, customer_name)
            if _CANCEL.search(plain) or _NO.match(plain):
                return Turn("Bine, nu fac nimic. Cu ce te mai pot ajuta?", None)
            # A short unclear answer ("da", "ok") gets the question once more. Anything longer is a new subject.
            if len(plain.split()) <= 2 and state.get("tries", 0) < 1:
                return _retry(state, "Alege una dintre variante: doar instrucțiuni, sau o fac eu.", [INSTRUCTIONS, DO_IT])
            return None

        if _CANCEL.search(plain) and stage != "otp":
            return Turn("Bine, am oprit solicitarea. Cu ce te mai pot ajuta?", None)

        if stage == "pick_credit":
            options = data.get("options", {})
            cid = _pick(text, options)
            if cid is None:
                return _retry(state, "Alege unul dintre credite.", list(options))
            state = {**state, "data": {**data, "credit_id": cid}}
            return _after_pick(state, customer_id, customer_name)

        if stage == "collect":
            slots = _slots(service, data)
            key = slots[0][0]
            new = dict(data)
            try:
                _store(service, key, text, new)
            except _Retry as r:
                return _retry(state, str(r), slots[0][2])
            return _ask_next(service, {**state, "data": new, "tries": 0}, customer_id, customer_name)

        if stage == "confirm":
            if _YES.match(plain):
                action = _OTP[service]
                if action:
                    return _send_code(customer_id, state, action, _otp_params(service, data), "Perfect.")
                if service in NEEDS_PERSON:
                    return _to_person(service, data)
                return _execute(service, customer_id, customer_name, data)
            if _NO.match(plain) or _CANCEL.search(plain):
                return Turn("Bine, am oprit solicitarea. Cu ce te mai pot ajuta?", None)
            return _retry(state, "Confirmi solicitarea? Răspunde „Da” sau „Nu”.", [YES, NO])

        if stage == "credit_offer":
            cid = data["credit_id"]
            # Refusing is checked first: "refuz oferta" also contains the word of the accept button.
            if _NO.match(plain) or "refuz" in plain:
                bankdb.decline_credit(customer_id, cid)
                return Turn("Am refuzat oferta. Nu s-a retras nicio sumă și nu s-a creat niciun credit.", None)
            if _YES.match(plain) or "accept" in plain:
                return _send_code(customer_id, {**state, "service": "credit_open"}, "credit_accept", {"credit_id": cid}, "Bine.")
            return _retry(state, "Accepți oferta de credit sau o refuzi?", [ACCEPT, DECLINE])

        if stage == "otp":
            otp = state["otp"]
            if _plain(text) == _plain(NEW_CODE) or "alt cod" in plain or "nou" in plain and "cod" in plain:
                return _send_code(customer_id, state, otp["action"], otp["params"], "Bine.")
            if _CANCEL.search(plain):
                return Turn("Bine, am oprit solicitarea. Nu s-a făcut nicio operațiune.", None)
            code = re.sub(r"\D", "", text)
            if len(code) != 6:
                return _retry(state, "Codul are 6 cifre. Scrie-l așa cum l-ai primit prin SMS.", [NEW_CODE, CANCEL])
            try:
                bankdb.verify_otp(customer_id, otp["action"], otp["params"], otp["id"], code)
            except BankError as exc:
                return Turn(exc.message, {**state, "tries": 0}, [NEW_CODE, CANCEL], hide_input=True)
            if otp["action"] == "credit_accept":
                bankdb.accept_credit(customer_id, otp["params"]["credit_id"])
                turn = Turn("Gata, creditul e acceptat și suma a fost virată în contul tău.", None)
            elif service in NEEDS_PERSON:
                turn = _to_person(service, data)
            else:
                turn = _execute(service, customer_id, customer_name, data)
            turn.hide_input = True
            return turn
    except BankError as exc:
        return Turn(f"Nu am putut face solicitarea: {exc.message}", None, hide_input=stage == "otp")
    return None
