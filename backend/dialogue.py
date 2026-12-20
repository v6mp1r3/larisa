"""What Larisa does before she hands a conversation to a person: she asks, she remembers, and she notices when it is solved.

The decision model still decides the department. This file only decides the next step:
  fraud, or the customer asks for a person  -> a person, at once
  the model is sure                         -> a useful answer; without one, ask what happened, then a person
  the model is not sure                     -> ask, at most two times, then a person
  "thanks, I managed"                       -> close the conversation
Nothing is ever done for the customer while the model is unsure.
"""
from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass, field

from backend.knowledge_retriever import retriever
from backend.resume import (
    AUTO_THRESHOLD,
    SOLVED_REPLY,
    build_department_reply,
    focused_reply,
    illegal_safety_reply,
    is_generic_card_tip,
    privacy_safety_reply,
    violence_safety_reply,
)

MAX_UNSURE_QUESTIONS = 2
HELPED = "Te-am ajutat?"
ANYTHING_ELSE = "Cu plăcere! Mai pot să te ajut cu ceva?"
HANDOVER = "Te conectez cu un operator. I-am trimis deja tot ce mi-ai scris, ca să nu trebuiască să repeți."
COMING = "Bine, un operator îți va răspunde în curând. Vede deja conversația noastră, deci nu trebuie să repeți nimic."
NOT_HELPED = "Văd că răspunsul meu nu te-a ajutat. Un operator îți va răspunde în curând și vede deja conversația noastră."
WAITING = "Operatorul vede mesajul tău și îți răspunde în curând."
PERSON = "Vreau un operator"
SOLVED_CHIP = "S-a rezolvat, mersi"

# department -> (button, words of the question, next question, buttons with complete requests)
TOPICS: dict[str, tuple[str, str, str, tuple[str, ...]]] = {
    "CARD": ("Card", "un card", "Ce s-a întâmplat cu cardul?",
             ("Am pierdut cardul", "Cardul nu mai lucrează", "Am uitat PIN-ul de la card", "Vreau un card nou")),
    "CREDIT": ("Credit", "un credit", "Ce vrei să afli despre credit?",
               ("Vreau un credit nou", "Vreau să achit creditul mai devreme", "Nu pot plăti rata la credit luna asta")),
    "TRANSFER": ("Transfer sau plată", "un transfer", "Ce s-a întâmplat cu banii trimiși?",
                 ("Banii trimiși nu au ajuns", "Am trimis bani la persoana greșită", "Cât costă un transfer?")),
    "APP": ("Aplicația", "aplicația băncii", "Ce nu merge în aplicație?",
            ("Nu pot intra în aplicație", "Nu îmi vine codul SMS în aplicație", "Aplicația se închide singură")),
    "ACCOUNT": ("Cont sau depozit", "un cont", "Ce ai nevoie pentru cont?",
                ("Îmi trebuie un extras de cont", "Vreau să deschid un cont", "Ce dobândă are depozitul?")),
}
OTHER_CHIP = "Altceva"

# Common problems: (department, words without diacritics, first steps to try)
HELP: tuple[tuple[str, str, str], ...] = (
    ("APP", r"parol|пароль|nu pot (?:intra|accesa)|nu ma lasa|не могу (?:войти|зайти)|login|logh",
     "Pe ecranul de intrare apasă „Am uitat parola”, confirmă numărul de telefon și alege o parolă nouă. Dacă ai încercat de mai multe ori, accesul se poate bloca pentru siguranță și atunci te ajută un operator."),
    ("APP", r"sms|codul? nu|nu .{0,12}vine .{0,10}cod|код",
     "Verifică dacă telefonul are semnal și dacă la bancă e trecut numărul tău de acum. Așteaptă două minute, apoi cere codul din nou. Nu spune nimănui codul, nici dacă sună cineva „de la bancă”."),
    ("APP", r"inchide|eroare|ошибк|nu (?:se )?(?:deschide|merge|lucreaza|porneste)|bloc(?:heaza|at)|не (?:работает|открывается)|вылетает",
     "Actualizează aplicația la ultima versiune, repornește telefonul și verifică internetul. Dacă tot nu merge, scrie-mi exact ce apare pe ecran."),
    ("CARD", r"nu (?:mai )?(?:lucreaza|merge|trece|functioneaza)|не (?:работает|проходит)|contactless|respins|refuzat",
     "Verifică trei lucruri: cardul nu este expirat, ai destui bani pe cont și cardul nu e blocat în aplicație (Carduri → Securitate). Încearcă și cu PIN, nu doar contactless. Dacă tot nu merge, îl înlocuim la orice sucursală, cu buletinul."),
    ("TRANSFER", r"gresit|alt(?:a|ei) persoan|ошибочно|не тому|alt numar",
     "Cu cât ne anunți mai repede, cu atât mai bine. Banca nu poate lua banii înapoi fără acordul persoanei care i-a primit, dar îi poate trimite o cerere de returnare. Un operator poate face asta."),
    ("TRANSFER", r"(?:de )?doua ori|dubl|дважды|два раза",
     "Compară în Istoric data, ora și suma celor două plăți: uneori una e doar o rezervare care dispare singură. Dacă ambele apar ca „Finalizat”, un operator poate cere returnarea banilor."),
    ("TRANSFER", r"nu (?:a|au|mi)\W?.{0,12}(?:ajuns|venit|intrat|primit)|nu .{0,10}(?:ajung|vin|primesc)|n-?a(?:u)? (?:ajuns|venit)|intarzi|не (?:пришл|дошл|поступ)\w*|astept",
     "Uită-te în aplicație, la Istoric, ce scrie lângă transfer. „În procesare” înseamnă că banii sunt pe drum, iar „Refuzat” că se întorc pe contul tău. Dacă scrie „Finalizat” și banii tot nu au ajuns, un operator poate urmări plata."),
    ("CREDIT", r"nu (?:am cum sa |mai )?pot .{0,14}(?:plat|achit)|aman|intarzi|не могу (?:платить|оплатить)|отсроч",
     "E bine că ne spui din timp. În funcție de contract, banca poate discuta cu tine un alt grafic de plată sau o amânare. Un operator îți spune ce variante ai."),
    ("CREDIT", r"mai devreme|anticipat|inainte de termen|досрочн",
     "Poți achita creditul mai devreme, tot sau o parte. Suma exactă de azi o vezi în contul tău, la Credite."),
    ("ACCOUNT", r"\bextras|выписк",
     "Extrasul îl descarci singur din contul tău: intră în cont, alege Extras și perioada. Pentru un extras cu ștampilă, vino la orice sucursală cu buletinul."),
    ("ACCOUNT", r"schimb\w* (?:\w+ )?(?:numar|telefon|adres|nume|buletin|pasaport)|(?:numar|telefon|adres|nume|buletin)\w* nou",
     "Unele date le schimbi singur, din profilul tău. Pentru nume, buletin sau numărul de telefon vino la orice sucursală, cu buletinul."),
)
_INFORMATION = re.compile(r"\?|^(?:ce|cat|cati|cate|care|cum|cand|unde|este|poate|pot|se poate|что|как|сколько|какой|какая|какие|где|когда|можно)\b")
_PROBLEM = re.compile(r"\bnu (?:mai |imi |mi |se |ma |pot )?\w+|\bam (?:uitat|pierdut)\b|\beroare\b|\bproblem\w*|\bне \w+")
SURE_QUOTE = 14  # score of the document search below which a quote is usually about something else
_TOPIC_WORDS = {
    "CARD": r"card\w*|cartel\w*|карт\w*|карточк\w*|kart\w*", "CREDIT": r"credit\w*|кредит\w*|kredit\w*|rata|rate",
    "TRANSFER": r"transfer\w*|plat[ai]\w*|перевод\w*|платеж\w*|perevod\w*", "APP": r"aplicati\w*|приложени\w*|internet banking|online banking",
    "ACCOUNT": r"cont|contul\w*|depozit\w*|счет\w*|депозит\w*", "OTHER": r"altceva|alta intrebare|другое|другой вопрос"}
_FILL = r"(?:(?:da|nu|ok|bine|pai|e|este|ii|vorba|despre|de|un|o|am|intrebare|sau|la|про|о|это|вопрос)\W+)*"

_SOLVED = re.compile(
    r"\bam reusit\b|^reusit\b|\bs\W?a (?:rezolvat|reusit)\b|\bam rezolvat\b|\b(?:problema )?(?:e |este )?rezolvat[a]?\b|\bmerge (?:acum|deja)\b|\b(?:acum|deja) (?:merge|lucreaza)\b"
    r"|\blucreaza (?:acum|deja)\b|\bnu mai (?:am nevoie|trebuie|e nevoie)\b|\bm\W?ai ajutat\b|\btotul (?:e )?(?:ok|bine|in regula)\b"
    r"|получилось|\bрешил\w*|\bрешен\w*|\bзаработал\w*|\bвсе (?:хорошо|ок|работает|в порядке)\b|\bразобрал\w*|\bуже не (?:надо|нужно)\b"
    r"|\bpoluc\w*los\w*|\bzarabotal\w*|\bsolved\b|\bit works\b|\bfixed\b")
_FINISHED = re.compile(
    r"^(?:nu|нет|no)\W+(?:mersi|multumesc|merci|ms|спасибо|thanks|thank you)\b|\b(?:asta e tot|atat tot|e tot|это все)\b|\b(?:la revedere|do svidania|до свидания)\b|^(?:pa|пока)\W*$")
_NOT_YET = re.compile(r"\b(?:nu|n|nam|nici|inca|не|нет|not|aproape|daca|если|cand|когда)\b")
_NEW_REQUEST = re.compile(
    r"\?|\b(?:dar|insa|totusi|vreau|cum|unde|cat|care|de ce|gresit\w*|eroare|altceva|но|хочу|как|где|сколько|почему|ошибк\w*|but)\b")
_THANKS = {"mersi", "multumesc", "multumim", "merci", "ms", "mersic", "спасибо", "thanks", "thank", "spasibo"}
_POLITE = _THANKS | {"mult", "multe", "frumos", "ok", "bine", "perfect", "super", "bun", "gata", "da", "foarte", "tare", "you", "большое", "хорошо", "ок", "ладно",
                     "bolshoe", "pentru", "ajutor", "informatie", "raspuns", "larisa", "si", "va", "iti", "inteles", "am", "понятно"}
_GREETING = re.compile(r"^(?:buna(?: ziua| seara| dimineata)?|salut\w*|alo|hei|hello|hi|noroc|ziua buna|привет|здравствуйте|добрый (?:день|вечер)|доброе утро)[\s!.,)]*(?:larisa|лариса)?[\s!.,)]*$")
_PERSON = re.compile(r"\b(?:operator\w*|consultant\w*|om viu|om real|persoana (?:reala|vie)|cu (?:un om|o persoana|cineva)|оператор\w*|человек\w*|сотрудник\w*|operatr\w*|human|real person)\b")
_ASKING = re.compile(r"\b(?:vreau|vrea|as vrea|doresc|pot|putem|conect\w*|chem\w*|dati|da|leg\w*|trebuie|vorb\w*|хочу|можно|соедин\w*|позов\w*|дайте|нужен|поговор\w*|want|need|speak|talk)\b")
_YES, _NO = {"da", "да", "yes", "aha", "sigur", "ага"}, {"nu", "нет", "no", "deloc"}


def _plain(text: str) -> str:
    """Lower case, without Romanian diacritics. Russian й and ё: й stays, ё becomes е."""
    kept = text.lower().replace("й", "\0")
    return "".join(c for c in unicodedata.normalize("NFD", kept) if unicodedata.category(c) != "Mn").replace("\0", "й")


def words(text: str) -> list[str]:
    return re.findall(r"[^\W_]+", _plain(text))


def is_solved(text: str) -> bool:
    """"bine, mersi, am reușit să scot" yes; "nu am reușit", "am reușit, dar..." no."""
    t = _plain(text).strip()
    if len(words(t)) > 14 or _NEW_REQUEST.search(t):
        return False
    if _FINISHED.search(t):
        return True
    for part in re.split(r"[,.;!\n]+", t):
        found = _SOLVED.search(part)
        if found and not _NOT_YET.search(part[:found.start()]):
            return True
    return False


def is_thanks(text: str) -> bool:
    w = words(text)
    return 0 < len(w) <= 8 and any(x in _THANKS for x in w) and all(x in _POLITE for x in w)


def wants_person(text: str) -> bool:
    """"Vreau un operator", "оператор" yes; "nu vreau operator", "operatorul de telefonie..." no."""
    t = _plain(text)
    w = words(t)
    return len(w) <= 12 and bool(_PERSON.search(t)) and (len(w) <= 2 or bool(_ASKING.search(t))) and not re.search(r"\b(?:nu|fara|не|без|telefonie|mobil|not)\b", t)


def is_greeting(text: str) -> bool:
    return bool(_GREETING.match(_plain(text).strip()))


def topic_only(text: str) -> str | None:
    """"Card", "e vorba despre un credit" -> the department. Anything that already says what happened -> None."""
    t = _plain(text).strip(" .!,")
    for department, (button, *_) in TOPICS.items():
        if t == _plain(button):
            return department
    for department, pattern in _TOPIC_WORDS.items():
        if re.fullmatch(_FILL + rf"(?:{pattern})", t):
            return department
    return None


@dataclass
class Step:
    """kind: solved, thanks, ask, person, answer, fraud. action: what is stored with the customer's message."""

    kind: str
    reply: str
    action: str | None
    buttons: list[str] = field(default_factory=list)


def open_question(history: list[dict]) -> list[dict]:
    """The customer's last messages that Larisa answered with a question, oldest first."""
    chain: list[dict] = []
    for m in reversed([m for m in history if m["sender"] == "customer"]):
        if m.get("action") != "clarify":
            break
        chain.insert(0, m)
    return chain


def context(text: str, history: list[dict]) -> str:
    """What the customer said before, if this message only makes sense together with it. Otherwise an empty string."""
    if wants_person(text):  # complete by itself: joined with an earlier problem it would look like that problem again
        return ""
    said = lambda m: m.get("edited_text") or m["raw_text"]
    chain = [said(m) for m in open_question(history) if not is_greeting(said(m))]
    if chain:
        return ". ".join(chain)
    last = [m for m in history if m["sender"] == "customer" and m.get("action") == "auto"]
    return said(last[-1]) if last and len(words(text)) <= 6 else ""


def useful_answer(full: str, department: str) -> str | None:
    """First steps for a common problem, a prepared answer, or a quote from the official documents. None: better to ask."""
    t = _plain(full)
    for d, pattern, steps in HELP:
        if d == department and re.search(pattern, t):
            return steps
    prepared = focused_reply(full, department)
    if prepared:
        return prepared
    if _INFORMATION.search(t) and not _PROBLEM.search(t):
        quote = retriever.build_grounded_answer(full, department=department, min_score=SURE_QUOTE)
        return quote.reply if quote and not is_generic_card_tip(quote.source_file, full) else None
    return None


def _question(scores: dict, unsure_before: int) -> tuple[str, list[str]]:
    likely = sorted((d for d in TOPICS if scores.get(d, 0) >= .10), key=lambda d: -scores[d])[:3]
    if unsure_before:  # the second question is an open one
        return ("Încă nu sunt sigură că am înțeles. Spune-mi cu cuvintele tale ce s-a întâmplat și ce vrei să facem.",
                [*(TOPICS[d][0] for d in likely), PERSON])
    if len(likely) == 1 or likely and scores[likely[0]] >= .55:
        _, name, question, options = TOPICS[likely[0]]
        return f"Cred că e vorba despre {name}. {question}", [*options, OTHER_CHIP]
    if likely:
        names = [TOPICS[d][1] for d in likely]
        return f"Vreau să te ajut cum trebuie. E vorba despre {', '.join(names[:-1])} sau {names[-1]}?", [*(TOPICS[d][0] for d in likely), OTHER_CHIP]
    return "Sigur, te ajut! Despre ce este vorba?", [*(t[0] for t in TOPICS.values()), OTHER_CHIP]


def next_step(text: str, full: str, route_result: dict, fraud_flag: bool, history: list[dict], *, joined: bool = False, waiting: bool = False, fraud_before: bool = False) -> Step:
    """text: this message. full: the cleaned message, with what was said before if needed. history: the messages before this one.

    joined: full contains earlier messages. route_result: after the safety rules. waiting: a person was already called. fraud_before: a scam was suspected earlier.
    """
    department, probability, action = route_result["department"], route_result["probability"], route_result["action"]
    answer = lambda act: build_department_reply(department, act, fraud_flag, raw_text=full)
    if fraud_flag:
        return Step("fraud", answer("human"), "human")

    refusal = violence_safety_reply(f"{text} {full}", fraud_flag=False)
    if refusal:
        needs_op = bool(re.search(r"card|carocic|cartoc|карт|bani|cont|pin|деньг", f"{text} {full}", re.IGNORECASE))
        return Step("person" if needs_op else "answer", refusal, "human" if needs_op else "auto")

    illegal_refusal = illegal_safety_reply(f"{text} {full}")
    if illegal_refusal:
        return Step("fraud", illegal_refusal, "human")

    privacy_refusal = privacy_safety_reply(f"{text} {full}")
    if privacy_refusal:
        return Step("answer", privacy_refusal, "auto")

    last_reply = next((m["raw_text"] for m in reversed(history) if m["sender"] == "ai_agent"), "")
    mine = set(words(text))
    if last_reply:
        if is_solved(text) or (last_reply.endswith(HELPED) and mine & _YES) or (last_reply == ANYTHING_ELSE and mine and mine <= _NO):
            if fraud_before:  # a possible scam is always checked by a person
                return Step("thanks", "Mă bucur! Pentru siguranța ta, un specialist antifraudă verifică totuși această conversație.", None)
            return Step("solved", SOLVED_REPLY, None)
        if is_thanks(text):
            return Step("thanks", "Cu plăcere! Un operator îți răspunde în curând." if waiting else ANYTHING_ELSE, None, [] if waiting else ["Nu, mersi", *(t[0] for t in TOPICS.values())])

    if wants_person(text):
        return Step("person", WAITING if waiting else COMING, "human")

    topic = topic_only(text)
    if not waiting and topic == "OTHER":
        return Step("ask", "Te ascult. Spune-mi cu cuvintele tale ce s-a întâmplat.", "clarify")
    if not waiting and topic:
        return Step("ask", TOPICS[topic][2], "clarify", [*TOPICS[topic][3], OTHER_CHIP])
    if not waiting and is_greeting(text):
        return Step("ask", "Bună! Cu ce te pot ajuta astăzi?", "clarify", [*(t[0] for t in TOPICS.values()), OTHER_CHIP])
    said = lambda m: m.get("edited_text") or m["raw_text"]
    asked = [m for m in open_question(history) if not is_greeting(said(m))]
    vague = department == "NONE" and asked and (joined or len(words(text)) <= 3)  # "hmm" after a question is not "nothing to do with the bank"
    if action == "auto" and not vague:
        found = answer("auto") if department == "NONE" else useful_answer(full, department)
        if found and found in last_reply and department != "NONE":  # never the same answer twice in a row
            return Step("person", WAITING if waiting else NOT_HELPED, "human")
        if found:
            return Step("answer", found, "auto", [t[0] for t in TOPICS.values()] if department == "NONE" else [SOLVED_CHIP, PERSON])
        if waiting:
            return Step("person", WAITING, "human")
        question, options = TOPICS[department][2:] if department in TOPICS else ("", ())
        if question and not any(m["sender"] == "ai_agent" and question in m["raw_text"] for m in history):
            return Step("ask", question, "clarify", [*options, OTHER_CHIP])
        return Step("person", HANDOVER, "human")
    if waiting:
        return Step("person", WAITING, "human")
    if department == "HUMAN" and probability >= AUTO_THRESHOLD and not joined:
        return Step("person", COMING, "human")

    unsure_before = sum(not topic_only(said(m)) for m in asked)
    if last_reply.endswith(HELPED) and mine & _NO and len(words(text)) <= 4:
        return Step("ask", "Îmi pare rău. Spune-mi ce nu a mers și căutăm altă soluție.", "clarify", [PERSON])
    if unsure_before >= MAX_UNSURE_QUESTIONS:
        return Step("person", HANDOVER, "human")
    known = useful_answer(full, department) if probability >= .5 else focused_reply(full, "")
    if known and known in last_reply:
        return Step("person", NOT_HELPED, "human")
    if known:  # a fixed answer about this topic exists: give it, and ask if it was the right one
        return Step("ask", f"{known} {HELPED}", "clarify", ["Da, s-a rezolvat", "Nu, am altă întrebare", PERSON])
    return Step("ask", *(lambda q: (q[0], "clarify", q[1]))(_question(route_result["all"] or {}, unsure_before)))
