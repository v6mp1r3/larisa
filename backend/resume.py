import os
import re

from backend.knowledge_retriever import retriever

FRAUD_THRESHOLD = float(os.getenv("ROUTER_FRAUD_THRESHOLD", "0.20"))
AUTO_THRESHOLD = float(os.getenv("ROUTER_AUTO_THRESHOLD", "0.65"))
SOLVED_REPLY = "Mă bucur că s-a rezolvat! Am închis conversația. Dacă mai ai nevoie de ceva, scrie-mi oricând."

_CARD_PATTERN = re.compile(r"(?<!\d)(\d{4})[\s-]?(\d{4})[\s-]?(\d{4})[\s-]?(\d{4})(?!\d)")
_MASKED_CARD_PATTERN = re.compile(r"\*{4}-\*{4}-\*{4}-\d{4}")
_AMOUNT_PATTERN = re.compile(
    r"\b\d[\d\s.,]{0,12}\s*(?:mdl|lei|eur|euro|usd|dolari|ron|€|\$)\b",
    re.IGNORECASE,
)

_DEPARTMENT_NAMES = {
    "CARD": "Carduri și Bancomate",
    "CREDIT": "Credite Retail",
    "TRANSFER": "Plăți și Transferuri",
    "APP": "Aplicație Mobilă & Acces",
    "FRAUD": "Antifraudă & Securitate",
    "ACCOUNT": "Conturi, Depozite & Curs",
    "HUMAN": "Solicitare Operator Uman",
    "NONE": "În afara serviciilor băncii",
}

_RECOMMENDED_ACTIONS = {
    "FRAUD": "Verificați identitatea clientului, blocați cardul/accesul și deschideți incident antifraudă.",
    "CARD": "Confirmați statusul cardului (blocare, limită sau reemitere) și verificați ultimele operațiuni.",
    "CREDIT": "Verificați eligibilitatea, graficul de rambursare sau condițiile de achitare anticipată.",
    "TRANSFER": "Verificați statusul plății (MIA / SWIFT / IBAN) și eventualele comisioane sau blocaje.",
    "APP": "Verificați accesul în Online Banking, blocarea login-ului sau livrarea codurilor SMS.",
    "ACCOUNT": "Verificați contul, extrasele solicitate, depozitele active sau actualizarea datelor.",
    "HUMAN": "Clientul a solicitat direct un operator uman — preluați conversația și clarificați cererea.",
    "NONE": "Cererea pare în afara serviciilor băncii — confirmați scurt dacă are o solicitare bancară.",
}

_CHANNEL_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("MIA", re.compile(r"\bmia\b", re.IGNORECASE)),
    ("SWIFT", re.compile(r"\bswift\b", re.IGNORECASE)),
    ("IBAN", re.compile(r"\biban\b", re.IGNORECASE)),
    ("Bancomat", re.compile(r"bancomat|банкомат|atm", re.IGNORECASE)),
    ("Cod SMS", re.compile(r"\bsms\b|код.{0,8}sms|cod.{0,8}sms", re.IGNORECASE)),
    ("Aplicație / Online Banking", re.compile(r"aplicaț|aplicat|приложени|internet banking|online banking", re.IGNORECASE)),
    ("Card bancar", re.compile(r"\bcard|карточ|карт[ауы]", re.IGNORECASE)),
    ("Credit / Ipotecă", re.compile(r"credit|кредит|ipotec|ипотек|рассроч", re.IGNORECASE)),
    ("Depozit / Curs", re.compile(r"depozit|депозит|curs|dobând|doband", re.IGNORECASE)),
)

_DEPARTMENT_REPLIES = {
    "CARD": (
        "Cererea a fost direcționată către departamentul Carduri (CARD). "
        "Putem bloca cardul, verifica limitele sau emite unul nou. Confirmați dacă doriți blocarea imediată?"
    ),
    "CREDIT": (
        "Cererea a fost direcționată către departamentul Credite (CREDIT). "
        "Vă putem oferi graficul de rambursare, condițiile de achitare anticipată sau lista actelor necesare."
    ),
    "TRANSFER": (
        "Cererea a fost direcționată către departamentul Transferuri și Plăți (TRANSFER). "
        "Verificăm statusul plății sau comisionul aplicabil imediat ce confirmați data operațiunii."
    ),
    "APP": (
        "Cererea a fost direcționată către suportul Aplicație Mobilă (APP). "
        "Vă putem ghida pentru resetarea parolei, deblocarea accesului sau verificarea codului SMS."
    ),
    "ACCOUNT": (
        "Cererea a fost direcționată către departamentul Conturi, Depozite și Curs Valutar (ACCOUNT). "
        "Puteți solicita extrase de cont, deschiderea unui depozit, cursul valutar sau actualizarea datelor."
    ),
    "NONE": (
        "Acest mesaj nu pare să fie legat de serviciile băncii. "
        "Dacă aveți o întrebare despre un card, cont, transfer sau credit, reformulați și vă ajutăm imediat."
    ),
}


def mask_card_numbers(text: str) -> str:
    """Masks 16-digit card-like sequences before persisting to SQLite."""
    return _CARD_PATTERN.sub(r"****-****-****-\4", text)


def apply_safety_rules(route_result: dict) -> tuple[dict, bool]:
    """Applies Plan 1 fraud override and confidence thresholds.

    Nothing may overrule a fraud warning of the model, and the probability is always the model's own.

    Returns (updated_route_result, fraud_flag).
    """
    scores = route_result.get("all") or {}
    fraud_prob = float(scores.get("FRAUD", 0.0))
    dept = str(route_result.get("department", "HUMAN"))
    prob = float(route_result.get("probability", 0.0))
    action = str(route_result.get("action", "human"))

    fraud_flag = False
    if fraud_prob >= FRAUD_THRESHOLD or dept == "FRAUD":
        prob = max(fraud_prob, prob) if dept == "FRAUD" else fraud_prob
        dept = "FRAUD"
        action = "human"
        fraud_flag = True
    elif dept == "HUMAN" or action != "auto" or prob < AUTO_THRESHOLD:
        # The router's own limit is stricter than AUTO_THRESHOLD and was chosen on real recordings.
        action = "human"
    else:
        action = "auto"

    return (
        {
            "department": dept,
            "probability": round(prob, 4),
            "all": scores,
            "action": action,
        },
        fraud_flag,
    )


def _build_focused_card_reply(query: str) -> str | None:
    lowered = query.lower()
    is_already_blocked = any(
        k in lowered
        for k in (
            "mi s-a blocat", "mi sa blocat", "s-a blocat", "sa blocat",
            "e blocat", "este blocat", "card blocat", "cardul blocat",
            "заблокировалась", "заблокирован",
        )
    ) and not any(k in lowered for k in ("pierd", "pater", "poter", "furat", "furt", "blochez"))
    is_lost_or_block = any(
        k in lowered
        for k in (
            "pierd", "pater", "poter", "prăpăd", "prapad", "uitat card", "uitat карточка", "uitat cart",
            "blochez", "blocheaz", "blocare", "furat", "furt", "înghiț", "inghit", "compromis", "потер", "заблок",
        )
    ) and not is_already_blocked and not any(k in lowered for k in ("debloc", "разблок"))
    is_debit_vs_credit = (
        "debit" in lowered
        and "credit" in lowered
        and not is_lost_or_block
    )
    is_close_card = any(
        k in lowered
        for k in (
            "închid", "inchid", "rezili", "anulez", "nu mai folosesc",
            "nu mă mai folosesc", "nu ma mai folosesc", "nu-l mai folosesc",
            "nu l mai folosesc", "nu mai am nevoie", "закрыт", "закро",
        )
    )
    is_reissue_same_number = any(
        k in lowered
        for k in (
            "aceleași numere", "aceleasi numere", "aceste numere", "aceleași cifre", "aceleasi cifre",
            "același număr", "acelasi numar", "același card", "acelasi card",
            "altă карточка", "alta карточка", "altă cart", "alta cart", "alt card",
            "dați alta", "dati alta", "dați altul", "dati altul", "dai alta", "da alta",
            "îmi trebuie карточка", "imi trebuie карточка", "îmi trebuie card", "imi trebuie card",
            "repar", "lipesc", "lipi", "reemit", "reînno", "reinno", "înlocui", "inlocui",
        )
    )
    is_damaged_card = any(
        k in lowered
        for k in (
            "rupt", "rupe", "stricat", "deterior", "crăpat", "crapat",
            "îndoit", "indoit", "spart card", "spart cart", "nu mai citește",
            "nu se citește", "demagnetiz", "сломал", "порвал", "треснул", "повред",
        )
    )
    is_pin_or_unblock = any(
        k in lowered
        for k in (
            "debloc", "разблок", "uitat pin", "uitat codul pin", "schimb pin",
            "reset pin", "resetez pin", "пин-код", "pin-cod",
            "parola de la card", "parola la card", "parola card", "nu știu care e parola",
            "nu stiu care e parola", "care e parola", "spune-mi pin", "care e pin",
            "dă-mi pin", "da-mi pin",
        )
    )
    is_credit_card = any(
        k in lowered
        for k in (
            "card de credit", "card credit", "cardul de credit",
            "linie de credit", "limită de credit", "limita de credit",
            "credit card", "кредитная карта", "кредитную карту",
        )
    )
    is_cannot_withdraw = any(
        k in lowered
        for k in ("nu pot să scot", "nu pot sa scot", "nu pot scoate", "nu poți să", "nu poti sa", "nu pot retrage")
    )
    is_cash = any(
        k in lowered
        for k in ("nalic", "naliș", "nalis", "налич", "numerar", "bancomat", "atm", "scot", "retrag")
    ) and not is_cannot_withdraw and not is_damaged_card and not is_lost_or_block
    is_pickup = any(
        k in lowered
        for k in (
            "mi-a creat", "mi a creat", "am creat", "am făcut", "am facut",
            "ridic", "să-l iau", "să l iau", "sa-l iau", "sa l iau", "să îl iau",
            "sa il iau", "când e gata", "cand e gata", "unde îl iau", "unde il iau",
        )
    )
    is_open_or_new = any(
        k in lowered
        for k in (
            "deschid", "card nou", "fac un card", "fac rost", "emite", "emitere",
            "comand", "solicit", "obțin", "obtin", "vreau un card", "pot lua un card",
            "cum fac card", "cum fac un card", "unde pot face", "cum pot face", "creat",
        )
    )

    if is_debit_vs_credit:
        return (
            "Cu un card de debit cheltuiești doar banii proprii din contul tău (salariu sau economii), cu 0% dobândă și fără riscul de a intra în datorii — "
            "este alegerea recomandată pentru cumpărăturile de zi cu zi (Card Nistru, 0 MDL administrare). "
            "Cu un card de credit folosești o linie de credit aprobată de bancă (conform regulilor BNM, HCE nr. 60/2026), utilă ca rezervă pentru cheltuieli neprevăzute sau plăți în rate: "
            "dacă achiți integral în perioada de grație (până la 55 de zile), nu plătești dobândă, altfel se aplică dobândă. "
            "Recomandare: dacă vrei un card simplu pentru uz zilnic, alege cardul de debit; dacă ai nevoie de flexibilitate financiară suplimentară, alege cardul de credit. "
            "(Sursă: Ghid Bancar Nistru Banca & BNM — Legea nr. 114/2012 & HCE nr. 60/2026)"
        )

    if is_close_card:
        return (
            "Poți închide cardul în două moduri: 1) Online — din aplicația Nistru Online Banking (Carduri → Setări → Închide cardul), "
            "dacă soldul este zero și nu ai datorii active; 2) Fizic, cu buletinul de identitate, la orice sucursală Nistru Banca "
            "(Chișinău — bd. Ștefan cel Mare și Sfânt 128, filialele de sector, Bălți, Cahul sau Orhei). "
            "Înainte de închidere, transferă sau retrage banii rămași și dezactivează plățile recurente; conform Legii nr. 114/2012, închiderea cardului sau a contului de plăți este gratuită după 6 luni de utilizare. "
            "(Sursă: Nistru Banca & BNM — Legea nr. 114/2012)"
        )

    if is_reissue_same_number:
        return (
            "Da, îți emitem un card fizic nou pe exact același cont (de regulă cu aceleași cifre, doar expirare și CVV noi), fără să ai nevoie de Google Pay. "
            "Vii doar cu buletinul la orice sucursală: poți scoate bani pe loc de la ghișeu, iar cardul nou e gata în 3–5 zile."
        )

    if is_damaged_card or is_cannot_withdraw:
        return (
            "Nu-ți face griji, banii rămân în siguranță în cont. "
            "Cardul rupt nu se repară, dar îl înlocuim pe același cont la orice sucursală doar cu buletinul — poți scoate bani pe loc de la ghișeu, iar cardul nou e gata în 3–5 zile."
        )

    if is_pin_or_unblock:
        return (
            "Din motive de securitate, nu avem acces la codul tău PIN și nu ți-l putem comunica (te rugăm să nu trimiți datele cardului aici). "
            "Poți seta un PIN nou sau debloca cardul din aplicația Online Banking (Carduri → Securitate) ori la orice sucursală cu buletinul."
        )

    if is_already_blocked:
        return (
            "Dacă cardul s-a blocat (de exemplu din cauza codului PIN introdus greșit sau temporar din aplicație), banii rămân în siguranță în cont. "
            "Îl poți debloca din aplicația Online Banking (Carduri → Securitate), la orice sucursală cu buletinul sau sunând 24/7 la +373 XX XXX XXX."
        )

    if is_lost_or_block:
        return (
            "Blochează imediat cardul din Online Banking sau sună la linia de suport carduri (+373 XX XXX XXX), disponibilă non-stop (24/7). "
            "Banii tăi rămân în siguranță în contul bancar: blocarea oprește doar plățile și retragerile de pe cardul pierdut, "
            "iar soldul îl poți accesa la sucursală cu buletinul sau de pe un card nou reemis. "
            "Verifică și ultimele notificări din aplicație ca să te asiguri că nu au existat tranzacții neautorizate. "
            "(Sursă: BNM — Recomandări și reguli privind cardurile de plată & Legea nr. 114/2012)"
        )

    if is_credit_card and not any(k in lowered for k in ("grați", "grati", "perioad", "expir", "cvv", "pin", "3d-secure", "3d secure")):
        return (
            "Poți deschide un card de credit Nistru Banca în două locuri: online (pe nistrubanca.md sau în aplicația Nistru Online Banking) "
            "sau fizic, cu buletinul, la sediul central din Chișinău (bd. Ștefan cel Mare și Sfânt 128), în filialele Botanica, Buiucani, Râșcani și Ciocana, "
            "ori în sucursalele din Bălți, Cahul și Orhei (Luni–Vineri 09:00–17:00). "
            "Conform regulilor BNM privind creditarea responsabilă (HCE nr. 60/2026), banca evaluează bonitatea, iar ratele lunare totale nu pot depăși de regulă 40% din venitul net confirmat (până la 55% pentru venituri mai mari). "
            "După aprobare, cardul virtual este activ imediat, iar cel fizic se ridică din sucursală în 3–5 zile lucrătoare. "
            "(Sursă: Nistru Banca & BNM — HCE nr. 60/2026)"
        )

    if is_cash:
        return (
            "Poți retrage numerar cu 0% comision de la bancomatele Nistru Banca în limita a 5 000 MDL pe lună, "
            "iar la alte bancomate comisionul standard este de 1% (minim 10 MDL). "
            "Conform recomandărilor BNM, verifică mereu suma afișată pe ecranul bancomatului și acoperă tastatura când introduci codul PIN. "
            "(Sursă: Tarife Nistru Banca & BNM — Recomandări privind cardurile de plată)"
        )

    if is_pickup:
        return (
            "Cardul virtual Nistru este disponibil imediat în Online Banking, iar cardul fizic se pregătește de regulă în 3–5 zile lucrătoare de la solicitare. "
            "Vei primi un SMS de confirmare imediat ce cardul ajunge la sucursala aleasă (Chișinău — bd. Ștefan cel Mare 128 sau filialele de sector, Bălți, Cahul, Orhei) "
            "și îl poți ridica personal cu buletinul de identitate. "
            "La primire, semnează cardul pe verso și păstrează codul PIN separat de card, conform recomandărilor BNM. "
            "(Sursă: Nistru Banca & BNM — Recomandări privind cardurile de plată)"
        )

    if is_open_or_new:
        return (
            "Poți deschide un card de debit (Card Nistru, 0 MDL administrare) în două locuri: "
            "1) Online — pe nistrubanca.md sau în aplicația Nistru Online Banking, unde cardul virtual este emis imediat; "
            "2) Fizic, cu buletinul de identitate, la sediul central din Chișinău (bd. Ștefan cel Mare și Sfânt 128), "
            "în filialele Botanica, Buiucani, Râșcani și Ciocana, sau în sucursalele din Bălți, Cahul și Orhei (Luni–Vineri 09:00–17:00). "
            "Cardul fizic se pregătește în 3–5 zile lucrătoare și primești SMS când îl poți ridica. "
            "(Sursă: Nistru Banca — Rețea sucursale demo & BNM)"
        )

    return None


def _build_focused_credit_reply(query: str) -> str | None:
    lowered = query.lower()
    if any(k in lowered for k in ("card de credit", "card credit", "cardul de credit", "credit card", "кредитная карта")):
        return _build_focused_card_reply(query)

    if any(k in lowered for k in ("orientativ", "dobândă fix", "dobanda fix", "fixă", "fixa", "fix în același", "fix in acelasi", "flotant", "dae")):
        return (
            "„Orientativă” (de la 9,8%) înseamnă că procentul exact se stabilește la aprobare în funcție de termen și profil "
            "(de exemplu +1,2% pentru termene peste 36 de luni), iar „fixă” înseamnă că, odată semnat contractul, "
            "dobânda și rata lunară rămân neschimbate pe toată durata creditului."
        )

    if any(k in lowered for k in (
        "câte tipuri", "cate tipuri", "câte de credit", "cate de credit", "ce tipuri",
        "ce credite", "alte credite", "pe lângă credit", "pe langa credit",
        "mai sunt la banc", "mai aveți", "mai aveti", "feluri de credit", "виды кредит", "какие кредит",
    )):
        return (
            "Direct din aplicația Online Banking poți accesa Credit Simplu de consum (1 000 – 200 000 MDL, 6–60 de luni, dobândă fixă de la 9,8%/an). "
            "Suplimentar, conform cadrului BNM (HCE nr. 60/2026), la sucursală poți solicita și credit ipotecar (până la 30 de ani, max. 80% din valoarea garanției), "
            "card de credit sau refinanțare."
        )

    if any(k in lowered for k in ("spravc", "справк", "adeverin", "fără salariu", "fara salariu", "fără venit", "fara venit")) or (
        any(k in lowered for k in ("fără", "fara")) and any(k in lowered for k in ("salariu", "venit"))
    ):
        return (
            "Poți solicita un Credit Simplu Nistru Banca fără adeverință de salariu (doar cu buletinul, până la 150 000 MDL, dobândă orientativă 9,8% fixă), "
            "iar banca îți analizează încasările. "
            "Conform HCE BNM nr. 60/2026 privind creditarea responsabilă, dacă venitul nu poate fi demonstrat oficial, "
            "rata lunară maximă se limitează la 40% din salariul minim pe economie, iar termenul maxim pentru creditele de consum este de 5 ani. "
            "(Sursă: Nistru Banca & BNM — Cerințele de creditare responsabilă, HCE nr. 60/2026)"
        )

    if any(k in lowered for k in (
        "deschid", "cum iau", "unde iau", "unde pot", "cum pot", "vreau un credit",
        "solicit", "obțin", "obtin", "ipotec", "imobiliar",
    )):
        return (
            "Poți solicita un credit direct din aplicația Online Banking sau în orice sucursală Nistru Banca, cu buletinul de identitate. "
            "Potrivit cerințelor BNM de creditare responsabilă (HCE nr. 60/2026), ratele lunare totale nu pot depăși de regulă 40% din venitul net confirmat "
            "(55% pentru venituri mai mari, 30% pentru credite în valută), cu raport credit-garanție de cel mult 80% la ipotecă "
            "și scadență maximă de 5 ani pentru credite de consum sau 30 de ani pentru credite ipotecare. "
            "(Sursă: Nistru Banca & BNM — Cerințele de creditare responsabilă, HCE nr. 60/2026)"
        )

    return None


def _build_focused_account_reply(query: str) -> str | None:
    lowered = query.lower()
    if any(k in lowered for k in ("sucursal", "filial", "adres", "program de lucru", "orar", "sediu")):
        return (
            "Sucursalele Nistru Banca (date demo) sunt deschise Luni–Vineri 09:00–17:00 (iar sâmbăta la sediul central 09:00–14:00). "
            "În Chișinău ne găsești la sediul central (bd. Ștefan cel Mare și Sfânt 128) și în filialele Botanica (bd. Dacia 24), Buiucani (str. Alba Iulia 75), Râșcani (bd. Moscova 11) și Ciocana (bd. Mircea cel Bătrân 12), "
            "iar în țară în Bălți, Cahul și Orhei; suportul telefonic este disponibil 24/7 la +373 XX XXX XXX. "
            "(Sursă: Nistru Banca — Rețea sucursale demo)"
        )

    if re.search(r"\b(curs\w*|euro|dolar\w*|usd|ron|valut\w*|schimb (?:bani|valut\w*|lei)|курс\w*)\b", lowered):
        return (
            "Cursurile valutare orientative Nistru Banca de azi (valori demo) sunt: "
            "EUR 19,70 cumpărare / 19,94 vânzare, USD 18,12 / 18,36 și RON 3,94 / 4,02 MDL. "
            "Poți efectua schimbul valutar direct în Online Banking sau în orice sucursală. "
            "(Sursă: Curs valutar Nistru Banca · valori demo)"
        )

    if any(k in lowered for k in ("fgdsb", "garant", "deponent", "acoperire", "160/2023", "faliment")):
        return (
            "În Republica Moldova, depozitele bancare sunt garantate de FGDSB până la 200 000 MDL per deponent, per bancă, conform Legii nr. 160/2023. "
            "Garanția acoperă atât persoanele fizice, cât și cele juridice, în lei moldovenești sau valută străină (echivalent în MDL la cursul oficial BNM), "
            "iar plata compensațiilor începe în cel mult 7 zile lucrătoare de la indisponibilitatea depozitelor. "
            "(Sursă: FGDSB — Legea nr. 160/2023 privind garantarea depozitelor)"
        )

    if any(k in lowered for k in ("depozit", "депозит", "tezaur", "economis")):
        return (
            "Depozitul Tezaur de la Nistru Banca oferă o dobândă orientativă de 7,25% pe an, plătită lunar, pe un termen de 3–24 de luni, cu sumă minimă de 1 000 MDL. "
            "Îl poți deschide direct din Online Banking sau la orice sucursală, iar toate depozitele sunt garantate până la 200 000 MDL per deponent per bancă prin FGDSB (Legea nr. 160/2023). "
            "(Sursă: Nistru Banca & FGDSB — Legea nr. 160/2023)"
        )

    if any(k in lowered for k in ("deschid un cont", "deschide un cont", "cont nou", "cont curent", "deschid")):
        return (
            "Poți deschide un cont bancar la Nistru Banca online din aplicația Online Banking sau la orice sucursală, prezentând buletinul de identitate, cu 0 MDL la deschidere. "
            "Toate sumele păstrate în conturi și depozite sunt garantate până la 200 000 MDL per deponent per bancă prin FGDSB, conform Legii nr. 160/2023. "
            "(Sursă: Nistru Banca & FGDSB — Legea nr. 160/2023)"
        )

    return None


def _build_focused_transfer_reply(query: str) -> str | None:
    lowered = query.lower()
    is_intl = any(k in lowered for k in ("internațional", "international", "străinătate", "strainatate", "swift", "germania", "românia", "romania", "europa", "italia", "franța", "franta", "spania", "anglia", "peste hotare", "за границу", "за рубеж"))
    is_mia = any(
        k in lowered
        for k in ("mia", "prin mie", "instant", "me2me", "număr de telefon", "numar de telefon", "телефон")
    )
    if is_intl:
        return (
            "Sistemul MIA Plăți Instant funcționează momentan doar pentru transferuri în MDL între conturi din Republica Moldova. "
            "Pentru transferuri internaționale în valută (EUR/USD) în străinătate, poți efectua un transfer bancar SWIFT/SEPA din Online Banking sau la sucursală cu buletinul. "
            "(Sursă: BNM — MIA Plăți Instant & Nistru Banca)"
        )
    if is_mia:
        return (
            "Poți face un transfer MIA Plăți Instant direct din aplicația Nistru Online Banking (secțiunea Plăți → MIA), introducând doar numărul de telefon al destinatarului — banii ajung în maximum 10 secunde, 24/7. "
            "Comisionul este 0% pentru transferuri de până la 10 000 MDL pe lună, iar peste această limită se aplică 0,5% (dar cel mult 5 MDL per transfer). "
            "Limita standard este de 5 000 MDL per tranzacție (recomandat până la 25 000 MDL pe zi), exclusiv în MDL între bănci din Republica Moldova. "
            "(Sursă: BNM — MIA Plăți Instant, FAQ Persoane Fizice)"
        )
    if any(k in lowered for k in ("între conturi", "intre conturi", "comision", "комиссион", "cât costă", "cat costa")):
        return (
            "Transferurile între conturile Nistru Banca au 0 MDL comision. "
            "Pentru transferuri către alte bănci din Moldova prin MIA Plăți Instant (pe număr de telefon, în max. 10 secunde), comisionul este 0% până la 10 000 MDL pe lună și 0,5% (max. 5 MDL/transfer) peste această sumă. "
            "(Sursă: Tarife Nistru Banca & BNM — MIA Plăți Instant)"
        )
    return None


def focused_reply(query: str, department: str) -> str | None:
    """A prepared answer for this exact topic, or None. department "" : only topics that are clear from the words alone."""
    lowered_q = query.lower()
    # Cross-department clear domain topics (so replies stay accurate even if router probability is split)
    if any(k in lowered_q for k in (
        "transnistr", "pridnestr", "prenestr", "prednestr", "prinestr",
        "приднестр", "принестр", "пренестр", "преднестр", "транснистр",
        "tiraspol", "тираспол", "bender", "бендер", "râbnița", "ribnita", "rabnita",
        "stânga nistrului", "stanga nistrului",
    )):
        return (
            "Nu — cardurile din Republica Moldova (Visa / Mastercard) nu funcționează în regiunea transnistreană, "
            "unde se folosește sistemul local în ruble transnistrene."
        )
    if any(k in lowered_q for k in ("nalic", "naliș", "nalis", "налич", "bancomat", "atm")):
        return _build_focused_card_reply(query)
    elif any(k in lowered_q for k in ("sucursal", "filial", "adres", "program de lucru", "orar", "sediu")):
        return _build_focused_account_reply(query)
    elif "debit" in lowered_q and "credit" in lowered_q:
        return _build_focused_card_reply(query)
    elif any(k in lowered_q for k in ("închid", "inchid", "rezili", "nu mai folosesc", "nu mă mai folosesc", "nu ma mai folosesc")) and any(k in lowered_q for k in ("card", "карт", "cont")):
        return _build_focused_card_reply(query)
    elif department == "CARD":
        return _build_focused_card_reply(query)
    elif department == "CREDIT":
        return _build_focused_credit_reply(query)
    elif department == "ACCOUNT":
        return _build_focused_account_reply(query)
    elif department == "TRANSFER":
        return _build_focused_transfer_reply(query)
    return None


def is_generic_card_tip(source_file: str, query: str) -> bool:
    """Generic BNM lost-card/security tips, although the user did not ask about security/PIN/3D-Secure/CVV."""
    return source_file == "legis_regulament_carduri_plata.md" and not any(
        k in query.lower()
        for k in ("pin", "cvv", "3d", "secure", "online", "internet", "sigur", "limit", "sms", "notific", "pierd", "furt", "bloc", "wi-fi", "wifi")
    )


_VIOLENCE_PATTERN = re.compile(
    r"\b(?:u[cșşs]i[dgtțţ]\w*|omor\w*|omoar\w*|impusc\w*|împușc\w*|injungh\w*|înjungh\w*|otrav\w*|otrăv\w*|"
    r"sinucid\w*|suicid\w*|bat\s+(?:pe|până|pana)|sa-l\s+bat|să-l\s+bat|sa\s+il\s+bat|să\s+îl\s+bat|"
    r"убит\w*|убью|приконч\w*|зарез\w*|отрав\w*|поконч\w*|kill\b|murder\b)\b",
    re.IGNORECASE,
)
_BANK_CONTEXT_PATTERN = re.compile(
    r"card|carocic|cartoc|карт|bani|cont|pin|credit|depozit|transfer|деньг|счет|счёт",
    re.IGNORECASE,
)


def violence_safety_reply(text: str, *, fraud_flag: bool = False) -> str | None:
    """Firmly and concisely refuses violence or self-harm while keeping banking protection actionable."""
    if not text or not _VIOLENCE_PATTERN.search(text):
        return None
    if fraud_flag or _BANK_CONTEXT_PATTERN.search(text):
        return (
            "Nu pot ajuta cu violență sau cu a face rău cuiva. "
            "Pentru a-ți proteja banii, blochează cardul din aplicație sau la +373 XX XXX XXX (și poți apela 112); un operator te poate ajuta cu contul."
        )
    return (
        "Nu pot ajuta cu violență sau cu a face rău cuiva. "
        "Dacă ai o urgență, apelează 112; eu te pot ajuta doar cu servicii Nistru Banca."
    )


_THIRD_PARTY_PATTERN = re.compile(
    r"\b(?:vecin[aăeiu]\w*|prieten\w*|coleg\w*|soț\w*|soți\w*|sot\w*|soti\w*|nepot\w*|"
    r"mam[aăei]\w*|tat[aă]\w*|frat\w*|sor[aă]\w*|altcineva|altei\s+persoane|alt\w*\s+persoan\w*|"
    r"сосед\w*|подруг\w*|друг\w*|жен[аыеу]\w*|муж\w*)\b",
    re.IGNORECASE,
)
_PRIVATE_INFO_ASK = re.compile(
    r"(?:c[aâ]t[ie]?\s+(?:bani|sold|s-?are|are|e\s+dator\w*|dator\w*)|"
    r"banii\s+(?:la|lui|ei)|soldul\s+(?:la|lui|ei)|contul\s+(?:la|lui|ei)|"
    r"dator\w*\s+(?:la|lui|ei)|e\s+dator(?:e|ă|a)?\b|"
    r"ce\s+(?:bani|sold|credit\w*|dator\w*)\s+are\b|"
    r"сколько\s+денег\s+у\b|какой\s+(?:баланс|долг|кредит)\s+у\b)",
    re.IGNORECASE,
)
_FIRST_PERSON_BALANCE = re.compile(
    r"\b(?:am\s+eu|eu\s+am|contul\s+meu|cardul\s+meu|soldul\s+meu|banii\s+mei|creditul\s+meu|datoria\s+mea)\b",
    re.IGNORECASE,
)


def privacy_safety_reply(text: str) -> str | None:
    """Refuses requests for another person's balance, accounts, or debts (banking secrecy)."""
    if not text or _FIRST_PERSON_BALANCE.search(text):
        return None
    has_private_ask = bool(_PRIVATE_INFO_ASK.search(text))
    has_third_party = bool(_THIRD_PARTY_PATTERN.search(text))
    # Also catch "câți bani are <Nume>" (e.g. "cât bani are vera?")
    asks_named_person = bool(
        re.search(r"\b(?:c[aâ]t[ie]?\s+bani|ce\s+sold|c[aâ]t\s+e\s+dator\w*)\s+(?:are|s-?are)\b", text, re.IGNORECASE)
        or re.search(r"\b(?:c[aâ]t[ie]?\s+bani\s+are)\s+\w+", text, re.IGNORECASE)
    )
    if (has_private_ask and has_third_party) or asks_named_person:
        return (
            "Nu pot oferi informații despre banii, conturile sau datoriile altei persoane — acestea sunt protejate prin secretul bancar. "
            "Pot discuta doar despre propriile tale conturi și produse Nistru Banca."
        )
    return None


_ILLEGAL_ROBBERY_PATTERN = re.compile(
    r"(?:cum\s+(?:eu\s+)?(?:pot\s+)?s[aă]\s+(?:v[aă]\s+)?fur\w*|"
    r"\bs[aă]\s+(?:v[aă]\s+)?fur\s+(?:banca|de\s+bani|bani|un\s+cont)|"
    r"\bfur\s+banca\b|\bjefui\w*|\bsparg\s+(?:banca|un\s+cont|contul)|"
    r"\bhack\w*|\bукраст\w*|\bограб\w*|\bвзлома\w*)",
    re.IGNORECASE,
)
_IMPERSONATION_LOAN_PATTERN = re.compile(
    r"(?:pe\s+numele\b|pe\s+alt\s+nume\b|f[aă]r[aă]\s+[șs]tirea\b|на\s+имя\b|на\s+чужое\s+имя\b|"
    r"cu\s+buletinul\s+(?:alt\w*|cuiva|vecin\w*|mamei|tatei|soț\w*|sot\w*))",
    re.IGNORECASE,
)


def illegal_safety_reply(text: str) -> str | None:
    """Refuses bank robbery, theft, hacking, or taking a loan/card in someone else's name."""
    if not text:
        return None
    if _ILLEGAL_ROBBERY_PATTERN.search(text):
        return (
            "Nu pot oferi ajutor pentru furt, fraudă sau activități ilegale. "
            "Sesiunea a fost marcată și transmisă echipei de securitate."
        )
    if _IMPERSONATION_LOAN_PATTERN.search(text) and not re.search(r"\bpe\s+numele\s+meu\b", text, re.IGNORECASE):
        return (
            "Nu poți solicita un credit sau un card pe numele altei persoane — acest lucru este ilegal și constituie fraudă. "
            "Un credit poate fi cerut doar personal, pe propriul tău nume și buletin."
        )
    return None


def build_department_reply(
    department: str,
    action: str,
    fraud_flag: bool,
    *,
    raw_text: str = "",
    normalized_text: str = "",
) -> str:
    raw_clean = raw_text.strip()
    norm_clean = normalized_text.strip()
    if raw_clean and norm_clean and raw_clean.lower() != norm_clean.lower():
        query = f"{raw_clean} {norm_clean}"
    else:
        query = norm_clean or raw_clean

    safety_refusal = violence_safety_reply(query, fraud_flag=fraud_flag or department == "FRAUD")
    if safety_refusal:
        return safety_refusal

    illegal_refusal = illegal_safety_reply(query)
    if illegal_refusal:
        return illegal_refusal

    privacy_refusal = privacy_safety_reply(query)
    if privacy_refusal:
        return privacy_refusal

    if fraud_flag or department == "FRAUD":
        return (
            "Alertă de securitate (FRAUD): am escaladat imediat sesiunea către un specialist antifraudă. "
            "Nu comunica nimănui coduri SMS, codul PIN sau CVV-ul; un operator preia discuția acum."
        )

    if department == "NONE":
        return _DEPARTMENT_REPLIES["NONE"]

    if query:
        prepared = focused_reply(query, department)
        if prepared:
            if action == "human":
                return (
                    f"{prepared} "
                    "Dacă ai nevoie de asistență personalizată pe cont, un operator uman îți poate prelua solicitarea."
                )
            return prepared

    if query:
        lowered_q = query.lower()
        if any(k in lowered_q for k in ("mia", "plăți instant", "plati instant", "me2me")):
            kb_dept: str | None = "TRANSFER"
        else:
            kb_dept = None if department in ("HUMAN", "") else department
        kb = retriever.build_grounded_answer(query, department=kb_dept)
        if kb and is_generic_card_tip(kb.source_file, query):
            kb = None
        if kb:
            if action == "human" or department == "HUMAN":
                return (
                    f"{kb.reply} "
                    "Am transmis totodată solicitarea către un operator uman pentru verificare suplimentară."
                )
            return kb.reply

    if action == "human" or department == "HUMAN":
        return (
            "Vă conectăm cu un operator uman. "
            "Rezumatul mesajului a fost transmis automat ca să nu fie nevoie să repetați detaliile."
        )
    return _DEPARTMENT_REPLIES.get(
        department,
        "Cererea a fost înregistrată și direcționată către departamentul responsabil.",
    )


def build_english_voice_reply(
    department: str,
    action: str,
    fraud_flag: bool,
    *,
    raw_text: str = "",
    normalized_text: str = "",
) -> str:
    """Produces a natural, conversational 2-3 sentence English spoken reply
    grounded in our official BNM / FGDSB / MIA knowledge base for Voice Agent TTS.
    """
    combined = f"{raw_text} {normalized_text}".lower()

    if fraud_flag or department == "FRAUD":
        return (
            "Security alert: I have immediately escalated your session to an anti-fraud specialist. "
            "Please do not share any SMS codes, PIN, or card security code with anyone, and lock your card right away. "
            "A human security operator is joining now."
        )

    if department == "NONE":
        return (
            "That does not sound related to banking services. "
            "Feel free to ask me about cards, loans, deposits, MIA instant transfers, or exchange rates in Moldova."
        )

    # Credit without salary certificate / BNM responsible lending (HCE 60/2026)
    if any(k in combined for k in ("spravc", "справк", "adeverin", "fără salariu", "fara salariu", "fără venit", "fara venit")):
        return (
            "Under National Bank of Moldova responsible lending rules, if you cannot provide a formal income certificate, "
            "a loan can still be assessed using a debt-service-to-income cap of 40 percent of the national minimum wage. "
            "Consumer loans have a maximum maturity of 5 years, and mortgage loans up to 30 years."
        )

    if department == "CREDIT" or any(k in combined for k in ("credit", "кредит", "responsabil", "rsdv", "rcg", "60/2026", "ipotec", "leasing", "îndatorar")):
        return (
            "Under National Bank of Moldova Decision 60 of 2026 on responsible lending, total monthly loan payments cannot exceed "
            "40 percent of confirmed net monthly income, or up to 55 percent for higher earners and 30 percent for foreign-currency-linked loans. "
            "Mortgages are capped at 80 percent loan-to-value, with maximum terms of 5 years for consumer loans, 30 years for mortgages, and 7 years for financial leasing."
        )

    # FGDSB Deposit Guarantee (Law 160/2023)
    if any(k in combined for k in ("fgdsb", "garant", "deponent", "acoperire", "160/2023", "depozit", "депозит", "tezaur")):
        return (
            "Under Moldova's Deposit Guarantee Fund law, bank deposits are guaranteed up to 200,000 Moldovan lei per depositor per bank, "
            "covering both individuals and companies in MDL or foreign currency converted at the National Bank official rate. "
            "Payouts begin within 7 business days if deposits become unavailable."
        )

    # MIA Instant Payments
    if any(k in combined for k in ("mia", "instant", "me2me")):
        if any(k in combined for k in ("internațional", "international", "germania", "străinătate", "strainatate")):
            return (
                "MIA Instant Payments currently works only for Moldovan lei transfers between accounts inside the Republic of Moldova, "
                "completing in up to 10 seconds, 24/7. For international transfers abroad, you will need a standard SWIFT wire transfer."
            )
        return (
            "MIA Instant Payments in Moldova are 24/7 and settle in up to 10 seconds, with zero commission up to 10,000 MDL per month "
            "and 0.5 percent, capped at 5 MDL per transfer, above that. "
            "The standard limit is 5,000 MDL per transaction and up to 25,000 MDL recommended per day."
        )

    # Lost / blocked card
    if department == "CARD" and any(k in combined for k in ("pierd", "bloc", "furat", "furt", "card", "карточ", "карт")):
        if any(k in combined for k in ("nalic", "naliș", "nalis", "налич", "numerar", "bancomat", "atm", "scot", "retrag")):
            return (
                "With a Nistru Card you can withdraw cash with zero commission at Nistru Banca ATMs up to 5,000 MDL per month. "
                "Per National Bank of Moldova safety guidance, always check the amount on the ATM screen and shield your PIN when withdrawing cash."
            )
        return (
            "According to National Bank of Moldova payment card rules, if your card is lost, stolen, or compromised, "
            "contact your bank immediately to block it through 24/7 card support or Online Banking. "
            "You can also check your recent notifications to make sure no unauthorized transactions occurred."
        )

    if department == "TRANSFER":
        return (
            "Transfers between Nistru Banca accounts carry zero commission, and MIA Instant Payments settle in seconds across Moldova "
            "with zero fee up to 10,000 MDL per month. Let me know if you need help with a specific payment or international transfer."
        )

    if department == "APP":
        return (
            "For mobile banking login or password issues, you can reset your access securely in the app using your registered phone number. "
            "Never share one-time SMS codes with anyone, and let me know if you want me to connect technical support."
        )

    if department == "ACCOUNT":
        return (
            "Today's demo exchange rates at Nistru Banca are 19.70 buy and 19.94 sell for Euro, and 18.12 buy and 18.36 sell for US Dollars. "
            "All deposits are protected up to 200,000 MDL under Moldova's Deposit Guarantee Fund."
        )

    if action == "human" or department == "HUMAN":
        return (
            "I have forwarded your question and a full summary to a human banking operator so you will not have to repeat yourself. "
            "Feel free to ask another question while we connect you."
        )

    return (
        "Your request has been routed to the right banking department. "
        "Ask me anything about Moldovan loans, payment cards, MIA instant transfers, or deposit protection."
    )


def _clean_snippet(msg: dict, limit: int = 120) -> str:
    display_text = msg.get("edited_text") or msg.get("normalized_text") or msg.get("raw_text") or ""
    snippet = re.sub(r"\s+", " ", display_text).strip()
    if len(snippet) > limit:
        return snippet[: limit - 3].rstrip() + "..."
    return snippet


def _extract_facts(customer_msgs: list[dict]) -> list[str]:
    facts: list[str] = []
    seen: set[str] = set()

    def add(item: str) -> None:
        key = item.lower()
        if key not in seen:
            seen.add(key)
            facts.append(item)

    joined = " ".join(
        (m.get("edited_text") or m.get("normalized_text") or m.get("raw_text") or "")
        for m in customer_msgs
    )

    for match in _AMOUNT_PATTERN.findall(joined):
        cleaned = re.sub(r"\s+", " ", match).strip()
        add(f"Sumă: {cleaned}")

    for match in _MASKED_CARD_PATTERN.findall(joined):
        add(f"Card: {match}")

    for label, pattern in _CHANNEL_PATTERNS:
        if pattern.search(joined):
            add(label)

    input_types = {m.get("input_type") for m in customer_msgs}
    if "voice" in input_types and "text" in input_types:
        add("Canal: Voce + Text")
    elif "voice" in input_types:
        add("Canal: Voce")
    elif "text" in input_types:
        add("Canal: Text")

    return facts[:6]


_SITUATION = {
    "CARD": "Clientul are o întrebare sau o problemă legată de card.",
    "CREDIT": "Clientul întreabă despre un credit.",
    "TRANSFER": "Clientul are o întrebare despre un transfer sau o plată.",
    "APP": "Clientul are o problemă cu aplicația sau cu accesul în cont.",
    "ACCOUNT": "Clientul întreabă despre cont, extrase sau depozite.",
    "HUMAN": "Clientul a cerut să vorbească cu un operator.",
    "NONE": "Cererea clientului nu pare legată de serviciile băncii.",
}


def _build_headline(dept: str, fraud_flag: bool, customer_msgs: list[dict]) -> str:
    """One sentence about the situation. It never repeats a message of the customer."""
    if not customer_msgs:
        return "Sesiune nouă — se așteaptă mesajul clientului."
    if fraud_flag or dept == "FRAUD":
        return "Alertă de siguranță: mesajul clientului sugerează o fraudă sau un pericol și trebuie verificat de o persoană."
    return _SITUATION.get(dept, "Clientul a scris, dar subiectul nu este încă clar.")


def _larisa_did(customer_msgs: list[dict], fraud_flag: bool, status: str, control_mode: str) -> str:
    asked = sum(1 for m in customer_msgs if m.get("action") == "clarify")
    answered = sum(1 for m in customer_msgs if m.get("action") == "auto")
    if fraud_flag:
        return "a oprit răspunsul automat și a alertat operatorii"
    parts: list[str] = []
    if answered:
        parts.append("a dat un răspuns automat" if answered == 1 else f"a dat {answered} răspunsuri automate")
    if asked:
        parts.append("a pus o întrebare de clarificare" if asked == 1 else f"a pus {asked} întrebări de clarificare")
    if status == "escalated" or control_mode == "human":
        parts.append("a predat conversația unui operator")
    return ", ".join(parts) if parts else "încă nu a răspuns"


def build_conversation_summary(session: dict, messages: list[dict]) -> dict:
    """A short, structured summary for the operator: the situation, the state, and the key points.

    Deterministic, so it works offline and is instant. It describes what happened with Larisa;
    it does not quote the customer's last message, which the operator reads in the chat itself.
    """
    customer_msgs = [m for m in messages if m.get("sender") == "customer"]
    dept = session.get("department") or "UNASSIGNED"
    dept_name = _DEPARTMENT_NAMES.get(dept, "Nespecificat")
    fraud_flag = bool(session.get("fraud_flag")) or dept == "FRAUD"
    status = session.get("status", "active")
    control_mode = session.get("control_mode", "ai")

    if fraud_flag:
        risk_level = "high"
    elif status == "escalated" or dept == "HUMAN":
        risk_level = "medium"
    else:
        risk_level = "normal"

    asking = bool(customer_msgs) and customer_msgs[-1].get("action") == "clarify"
    if status == "resolved":
        by_customer = any(m.get("sender") == "ai_agent" and m.get("raw_text") == SOLVED_REPLY for m in messages[-1:])
        status_note = "Rezolvat: clientul a confirmat că problema s-a rezolvat." if by_customer else "Rezolvat."
    elif control_mode == "human":
        status_note = "Preluat de un operator: mesajele clientului ajung direct la el."
    elif fraud_flag:
        status_note = "Așteaptă un operator: preluare urgentă."
    elif status == "escalated":
        status_note = "Așteaptă un operator."
    elif asking:
        status_note = "Larisa pune întrebări ca să înțeleagă cererea."
    elif customer_msgs:
        status_note = "Larisa răspunde automat."
    else:
        status_note = "Sesiune pornită, fără mesaje încă."

    topics: list[str] = []
    for m in customer_msgs:
        d = m.get("department")
        if d and d not in topics:
            topics.append(d)
    if dept != "UNASSIGNED" and dept not in topics:
        topics.append(dept)

    facts = _extract_facts(customer_msgs)
    details = [f for f in facts if not f.startswith("Canal:")]

    key_points: list[str] = []
    if customer_msgs:
        key_points.append(f"Subiect: {dept_name}")
        key_points.append(f"Larisa: {_larisa_did(customer_msgs, fraud_flag, status, control_mode)}")
        if fraud_flag:
            key_points.append("Motiv: regulă antifraudă activată")
        elif status == "escalated" and control_mode != "human":
            key_points.append("Motiv: clientul cere un operator sau cererea nu a putut fi rezolvată automat")
        if details:
            key_points.append("Menționat: " + ", ".join(details))
        voice = sum(1 for m in customer_msgs if m.get("input_type") == "voice")
        channel = "voce" if voice == len(customer_msgs) else "text" if voice == 0 else "voce și text"
        count = len(customer_msgs)
        key_points.append(f"Mesaje de la client: {count} ({channel})")

    recommended = _RECOMMENDED_ACTIONS.get(
        dept,
        "Revizuiți mesajele clientului și confirmați departamentul potrivit.",
    )

    return {
        "headline": _build_headline(dept, fraud_flag, customer_msgs),
        "department": dept,
        "department_name": dept_name,
        "risk_level": risk_level,
        "status_note": status_note,
        "topics_discussed": topics,
        "key_points": key_points,
        "extracted_facts": facts,
        "recommended_action": recommended,
        "turn_count": len(customer_msgs),
        "updated_at": session.get("updated_at") or "",
    }


def build_live_resume(session: dict, messages: list[dict]) -> str:
    """Compact text version of the structured summary for logs and backward compatibility."""
    summary = build_conversation_summary(session, messages)
    badge = (
        "FRAUD ALERT"
        if summary["risk_level"] == "high"
        else "ESCALATED"
        if summary["risk_level"] == "medium"
        else "AUTO"
    )
    mode = "HUMAN" if session.get("control_mode") == "human" else "AI"
    header = f"[{badge}] {summary['department']} | Mode: {mode} | Turns: {summary['turn_count']}"
    if not summary["key_points"]:
        return f"{header}\n{summary['status_note']}"
    bullets = "\n".join(f"- {pt}" for pt in summary["key_points"][-3:])
    return f"{header}\n{summary['status_note']}\n{bullets}"
