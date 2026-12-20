import os
import re

FRAUD_THRESHOLD = float(os.getenv("ROUTER_FRAUD_THRESHOLD", "0.20"))
AUTO_THRESHOLD = float(os.getenv("ROUTER_AUTO_THRESHOLD", "0.65"))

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


def build_department_reply(department: str, action: str, fraud_flag: bool) -> str:
    if fraud_flag or department == "FRAUD":
        return (
            "Alertă de securitate (FRAUD): am escaladat imediat sesiunea către un specialist antifraudă. "
            "Nu comunicați coduri SMS sau PIN-ul nimănui; un operator preia discuția acum."
        )
    if action == "human" or department == "HUMAN":
        return (
            "Vă conectăm cu un operator uman. "
            "Rezumatul mesajului a fost transmis automat ca să nu fie nevoie să repetați detaliile."
        )
    return _DEPARTMENT_REPLIES.get(
        department,
        "Cererea a fost înregistrată și direcționată către departamentul responsabil.",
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


def _build_headline(dept: str, fraud_flag: bool, customer_msgs: list[dict]) -> str:
    if not customer_msgs:
        return "Sesiune nouă — se așteaptă mesajul clientului."

    latest_snippet = _clean_snippet(customer_msgs[-1], limit=96)
    if fraud_flag or dept == "FRAUD":
        return f"Alertă antifraudă: {latest_snippet}"
    dept_name = _DEPARTMENT_NAMES.get(dept, dept)
    if len(customer_msgs) == 1:
        return f"{dept_name}: {latest_snippet}"
    return f"{dept_name} ({len(customer_msgs)} mesaje): {latest_snippet}"


def build_conversation_summary(session: dict, messages: list[dict]) -> dict:
    """Generates an instant, deterministic, structured summary for the Operator View."""
    customer_msgs = [m for m in messages if m.get("sender") == "customer"]
    dept = session.get("department") or "UNASSIGNED"
    dept_name = _DEPARTMENT_NAMES.get(dept, "Nespecificat")
    fraud_flag = bool(session.get("fraud_flag")) or dept == "FRAUD"
    status = session.get("status", "active")
    control_mode = session.get("control_mode", "ai")

    last_prob = None
    for m in reversed(customer_msgs):
        if m.get("probability") is not None:
            last_prob = float(m["probability"])
            break
    conf_pct = round(last_prob * 100) if last_prob is not None else None

    if fraud_flag:
        risk_level = "high"
    elif status == "escalated" or dept == "HUMAN":
        risk_level = "medium"
    else:
        risk_level = "normal"

    if status == "resolved":
        status_note = "Conversație marcată ca rezolvată."
    elif control_mode == "human":
        status_note = "Preluat de operator uman — mesajele clientului ajung direct aici."
    elif fraud_flag:
        conf_txt = f" ({conf_pct}%)" if conf_pct is not None else ""
        status_note = f"Necesită preluare urgentă — regulă antifraudă activată{conf_txt}."
    elif status == "escalated":
        conf_txt = f" (încredere {conf_pct}%)" if conf_pct is not None else ""
        status_note = f"Escaladat către operator uman{conf_txt}."
    elif customer_msgs:
        conf_txt = f" ({conf_pct}% încredere)" if conf_pct is not None else ""
        status_note = f"Gestionat automat de Larisa{conf_txt}."
    else:
        status_note = "Sesiune inițializată, fără mesaje încă."

    topics: list[str] = []
    for m in customer_msgs:
        d = m.get("department")
        if d and d not in topics:
            topics.append(d)
    if dept != "UNASSIGNED" and dept not in topics:
        topics.append(dept)

    key_points: list[str] = []
    recent_msgs = customer_msgs[-4:]
    start_idx = max(1, len(customer_msgs) - len(recent_msgs) + 1)
    for idx, msg in enumerate(recent_msgs, start=start_idx):
        snippet = _clean_snippet(msg, limit=130)
        if not snippet:
            continue
        channel = "voce" if msg.get("input_type") == "voice" else "text"
        edited_tag = ", corectat" if msg.get("edited_text") else ""
        key_points.append(f"#{idx} ({channel}{edited_tag}): {snippet}")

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
        "extracted_facts": _extract_facts(customer_msgs),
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
