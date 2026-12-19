import os
import re

FRAUD_THRESHOLD = float(os.getenv("ROUTER_FRAUD_THRESHOLD", "0.20"))
AUTO_THRESHOLD = float(os.getenv("ROUTER_AUTO_THRESHOLD", "0.65"))

_CARD_PATTERN = re.compile(r"(?<!\d)(\d{4})[\s-]?(\d{4})[\s-]?(\d{4})[\s-]?(\d{4})(?!\d)")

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


def build_live_resume(session: dict, messages: list[dict]) -> str:
    """Generates a deterministic, zero-latency live resume for the Operator View."""
    customer_msgs = [m for m in messages if m.get("sender") == "customer"]
    dept = session.get("department") or "UNASSIGNED"
    mode = "HUMAN" if session.get("control_mode") == "human" else "AI"
    fraud_flag = bool(session.get("fraud_flag"))
    status = session.get("status", "active")

    if fraud_flag:
        badge = "FRAUD ALERT"
    elif status == "escalated":
        badge = "ESCALATED"
    else:
        badge = "AUTO"

    last_prob = None
    for m in reversed(customer_msgs):
        if m.get("probability") is not None:
            last_prob = m["probability"]
            break

    conf_str = f" ({round(last_prob * 100)}%)" if last_prob is not None else ""
    header = f"[{badge}] {dept}{conf_str} | Mode: {mode} | Turns: {len(customer_msgs)}"

    if not customer_msgs:
        return f"{header}\nWaiting for customer message."

    recent = customer_msgs[-3:]
    lines = [header]
    for idx, msg in enumerate(recent, start=max(1, len(customer_msgs) - len(recent) + 1)):
        display_text = msg.get("edited_text") or msg.get("normalized_text") or msg.get("raw_text") or ""
        snippet = display_text.strip().replace("\n", " ")
        if len(snippet) > 140:
            snippet = snippet[:137] + "..."
        lines.append(f"- #{idx} ({msg.get('input_type', 'text')}): {snippet}")

    return "\n".join(lines)
