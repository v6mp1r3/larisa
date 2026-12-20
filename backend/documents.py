"""Contracts of the fictional Nistru Banca. Demo texts, not legal documents."""
from datetime import datetime

from backend import banking

BANK = "Nistru Banca S.A. (bancă fictivă, doar pentru demo)"


def _d(iso: str | None) -> str:
    return datetime.fromisoformat(iso).strftime("%d.%m.%Y %H:%M") if iso else "-"


def _party(customer: dict, profile: dict | None, iban: str) -> dict:
    return {
        "heading": "Părțile",
        "lines": [
            f"Banca: {BANK}",
            f"Clientul: {customer['name']}, email {customer['email']}",
            f"Telefon: {profile['phone'] if profile else '-'} · IDNP: {profile['idnp_masked'] if profile else '-'}",
            f"Cont curent: {iban}",
        ],
    }


def _mdl(n: float) -> str:
    return f"{n:,.2f} MDL"


def credit_contract(c: dict, customer: dict, profile: dict | None, iban: str) -> dict:
    rows = banking.schedule(c["amount"], c["months"], c["rate"])
    interest = round(sum(r["interest"] for r in rows), 2)
    return {
        "title": "Contract de credit Credit Simplu",
        "number": f"NB-CR-{c['id'][:8].upper()}",
        "date": _d(c["created_at"]),
        "sections": [
            _party(customer, profile, iban),
            {"heading": "Condițiile creditului", "lines": [
                f"Suma creditului: {_mdl(c['amount'])}, virată în contul curent",
                f"Durata: {c['months']} luni · rata lunară: {_mdl(c['monthly_payment'])}",
                f"Dobânda fixă: {c['rate']}% pe an · DAE: {c['apr']}%",
                f"Comision de acordare: {_mdl(c['fee'])}, reținut la virarea sumei",
                f"Dobânda totală pe perioadă: {_mdl(interest)} · total de plătit: {_mdl(round(sum(r['payment'] for r in rows), 2))}",
            ]},
            {"heading": "Rambursare", "lines": [
                "Ratele se plătesc lunar din contul curent, în aceeași zi a lunii în care a fost virată suma.",
                f"Achitare anticipată: se plătește principalul rămas plus un comision de {banking.EARLY_REPAYMENT_FEE * 100:g}% din el.",
                "Dobânda se calculează doar pentru perioada utilizată.",
            ]},
            {"heading": "Evaluarea cererii", "lines": [
                f"Venit declarat: {_mdl(c['income'])} · alte rate lunare: {_mdl(c['obligations'])}",
                f"Grad de îndatorare calculat: {round(c['dti'] * 100)}%",
            ]},
        ],
        "signed": f"Semnat electronic prin cod SMS la {_d(c['disbursed_at'])}" if c["disbursed_at"] else "Oferta nu este încă acceptată",
    }


def card_contract(card: dict, customer: dict, profile: dict | None, iban: str) -> dict:
    kind = banking.CARD_TYPES[card["card_type"]]
    return {
        "title": f"Convenție de card {kind['name']}",
        "number": f"NB-CD-{card['id'][:8].upper()}",
        "date": _d(card["created_at"]),
        "sections": [
            _party(customer, profile, iban),
            {"heading": "Cardul", "lines": [
                f"Tip: {kind['name']} · titular: {card['holder']}",
                f"Număr: 9701 •••• •••• {card['last4']} · expiră {card['expires']}",
                f"Ridicare: {card['branch']}",
                f"Comision de emitere: {_mdl(kind['issue_fee'])} · administrare: 0 MDL",
            ]},
            {"heading": "Limite și siguranță", "lines": [
                f"Limită zilnică implicită: {banking.DAILY_LIMIT[card['card_type']]:,} MDL, ajustabilă până la {banking.MAX_DAILY_LIMIT[card['card_type']]:,} MDL",
                f"Retragere de numerar la bancomat: până la {banking.ATM_MAX_PER_OPERATION:,} MDL pe operațiune, în multipli de {banking.ATM_STEP} MDL",
                "Clientul poate bloca cardul oricând. Nu comunica nimănui PIN-ul sau codurile SMS.",
            ]},
        ],
        "signed": f"Cerere semnată electronic la {_d(card['created_at'])}",
    }


def deposit_contract(d: dict, customer: dict, profile: dict | None, iban: str) -> dict:
    monthly = round(d["amount"] * d["rate"] / 100 / 12, 2)
    return {
        "title": "Contract de depozit Depozit Tezaur",
        "number": f"NB-DP-{d['id'][:8].upper()}",
        "date": _d(d["created_at"]),
        "sections": [
            _party(customer, profile, iban),
            {"heading": "Condițiile depozitului", "lines": [
                f"Suma: {_mdl(d['amount'])} · durata: {d['months']} luni · dobânda: {d['rate']}% pe an",
                f"Dobânda se plătește lunar în contul curent: {_mdl(monthly)}",
                "La scadență, suma depusă se returnează în contul curent.",
            ]},
            {"heading": "Retragere anticipată", "lines": [
                "Suma poate fi retrasă oricând. Dobânda deja plătită rămâne clientului, dobânda pentru lunile următoare nu se mai plătește.",
            ]},
        ],
        "signed": f"Semnat electronic prin cod SMS la {_d(d['created_at'])}",
    }
