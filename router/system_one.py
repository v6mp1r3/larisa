"""Our Jev-style decision model: you give a text, a question and the options; it gives a probability for every option.

    from router.system_one import decide
    decide({"state": "Короче, am uitat пин-код",
            "questions": {"team": {"type": "choice", "instructions": "Which department should get this message?",
                                   "criteria": {"CARD": "Lost or blocked card, PIN code", "CREDIT": "Loans"}},
                          "angry": {"type": "noul", "instructions": "Is the customer angry?"},
                          "urgent": {"type": "score", "instructions": "How urgent is it?", "criteria": ["can wait", "today", "now"]}}})

    .venv/bin/python -m router.system_one 8092      # a server with the same address as Jev: POST /v1/systemone

The request and the answer have the same form as Jev and Perplexity's pplx-decider, for text. Not supported: images and "locate".
Nothing is written by the model and nothing is sent online: one pass, one probability per option.

How it reads: the question and the message first, then every option after its own marker. An option sees the question, the
message and itself, but not the other options, and all options start at the same position. So their order cannot change the
answer (idea: ZeroPoint, arXiv 2611.12992; Valen, arXiv 2612.19976). One small shared layer turns the vector at each marker
into the score of that option, so the options can be new every time. Training: router/teach/system_one_train.py
"""
import json
import re
import sys
from functools import lru_cache
from pathlib import Path

FILE = Path(__file__).resolve().parent / "system_one" / "model.safetensors"
MARKER, END, START = 250001, 2, 0  # <mask>, </s> and <s> in the word table of XLM-RoBERTa
MAX_TOKENS = 4096
SPECIAL = re.compile(r"<(?:mask|/?s|pad|unk)>")


def problem():
    """Why the model file cannot be used, or an empty string. A clone without Git LFS has only a small pointer file."""
    how = "run: git lfs pull, or train it: python -m router.teach.system_one_train"
    if not FILE.exists():
        return f"{FILE} is missing, {how}"
    if FILE.stat().st_size < 300_000_000:
        return f"{FILE} is incomplete or a Git LFS pointer, {how}"
    return ""

# The question the website asks for every message, with the 8 departments as options.
RULES = ("Rules for unclear cases: a blocked card is CARD. A certificate about a loan is CREDIT. A late salary is TRANSFER. A blocked app login is APP. "
         "A statement for an embassy is ACCOUNT. FRAUD wins over every other department.")
BANK = ("You route messages for a bank in Moldova. Customers write in Romanian, Russian, or a mix of both, often in chat spelling. "
        "Which department should get this message? " + RULES)


class RequestError(ValueError):
    """The request does not follow the format."""


def clean(text):
    """A message cannot contain our markers."""
    return " ".join(SPECIAL.sub(" ", str(text)).split())


def encode(tokenizer, question, options, message):
    """(token numbers, part of each token) of one question. Part 0 is the question and the message, part k is option k.

    options: [(name, description or None)]. message: already normalized.
    """
    def ids(text):
        return tokenizer(clean(text), add_special_tokens=False).input_ids
    tokens = [START, *ids(question or "Which option fits this message?"), END, *ids(message), END]
    parts = [0] * len(tokens)
    for k, (name, description) in enumerate(options, 1):
        name = str(name).replace("_", " ")
        own = [MARKER, *ids(f"{name}: {description}" if description else name), END]
        tokens += own
        parts += [k] * len(own)
    return tokens, parts


def build(base, head_size=1024):
    """(body, head): the reading part, and the small part that turns a marker into a score."""
    import torch
    from transformers import AutoConfig, AutoModel, logging

    logging.set_verbosity_error()
    body = AutoModel.from_pretrained(base, local_files_only=True, dtype=torch.float32, add_pooling_layer=False)
    size = AutoConfig.from_pretrained(base, local_files_only=True).hidden_size
    return body, torch.nn.Sequential(torch.nn.Linear(size, head_size), torch.nn.GELU(), torch.nn.Linear(head_size, 1))


def scores(body, head, batch, device):
    """One tensor of option scores per question. batch: results of encode()."""
    import numpy as np
    import torch

    longest = max(len(tokens) for tokens, _ in batch)
    tokens, places = np.ones((len(batch), longest), np.int64), np.ones((len(batch), longest), np.int64)
    sees = np.zeros((len(batch), 1, longest, longest), bool)
    for i, (own, parts) in enumerate(batch):
        n, part = len(own), np.array(parts)
        tokens[i, :n] = own
        first = {k: int(np.argmax(part == k)) for k in set(parts)}  # where each part starts
        start = np.array([first[k] for k in parts])
        places[i, :n] = 2 + np.arange(n) - start + np.where(part > 0, (part == 0).sum(), 0)  # all options start at the same position
        sees[i, 0, :n, :n] = (part[:, None] == part[None]) | (part[None] == 0) | (part[:, None] == 0)
        sees[i, 0, n:, 0] = True  # empty places must look at something, nobody looks at them
    tokens = torch.tensor(tokens, device=device)
    hidden = body(input_ids=tokens, position_ids=torch.tensor(places, device=device), attention_mask=torch.tensor(sees, device=device)).last_hidden_state
    where = tokens == MARKER
    return torch.split(head(hidden[where]).squeeze(-1).float(), where.sum(1).tolist())


@lru_cache(maxsize=1)
def _load():
    import os

    os.environ.setdefault("HF_HUB_OFFLINE", "1")
    import torch
    from safetensors import safe_open
    from transformers import AutoTokenizer

    from router.common import cleanup_version

    if problem():
        raise FileNotFoundError(problem())
    with safe_open(FILE, "pt") as f:
        info = {k: json.loads(v) for k, v in f.metadata().items()}
        ours = {k: f.get_tensor(k).float() for k in f.keys()}
    if info["cleanup"] != cleanup_version():
        raise RuntimeError("The cleanup code changed after training. Train again.")
    body, head = build(info["base"])
    head.load_state_dict({k.removeprefix("head."): ours.pop(k) for k in list(ours) if k.startswith("head.")})
    if body.load_state_dict(ours, strict=False).unexpected_keys:
        raise RuntimeError("model.safetensors does not fit its base model")
    device = "mps" if torch.backends.mps.is_available() else "cpu"
    return body.to(device).eval(), head.to(device).eval(), AutoTokenizer.from_pretrained(info["base"], local_files_only=True), info


def info():
    return _load()[3]


def probabilities(asked):
    """[(question, [(name, description)], message, type)] -> (one list of probabilities per question, number of tokens read)."""
    import torch

    from router.common import normalize

    body, head, tokenizer, saved = _load()
    batch = [encode(tokenizer, q, o, normalize(m)) for q, o, m, _ in asked]
    if max(len(tokens) for tokens, _ in batch) > MAX_TOKENS:
        raise RequestError(f"The text and the options are too long: more than {MAX_TOKENS} tokens")
    out = []
    with torch.inference_mode():
        for i in range(0, len(batch), 16):
            found = scores(body, head, batch[i:i + 16], body.device)
            out += [torch.softmax(s.cpu().double() / saved["temperature"][kind], -1).tolist() for s, (*_, kind) in zip(found, asked[i:i + 16])]
    return out, sum(len(tokens) for tokens, _ in batch)


def departments(text):
    """One {department: probability} for a bank message."""
    from router.common import DEPARTMENTS

    options = list(DEPARTMENTS.items())
    return dict(zip(DEPARTMENTS, probabilities([(BANK, options, text, "choice")])[0][0]))


def _options(name, q):
    """[(name, description)] of one question, after checking it."""
    kind, criteria = q.get("type"), q.get("criteria")
    if kind == "choice":
        if not isinstance(criteria, dict) or not 1 <= len(criteria) <= 255:
            raise RequestError(f"{name}: a choice needs criteria, 1 to 255 options as {{name: description or null}}")
        return list(criteria.items())
    if kind == "noul":
        told = criteria or {}
        return [("yes", told.get("true")), ("no", told.get("false"))]
    if kind == "score":
        if not isinstance(criteria, list) or not 2 <= len(criteria) <= 255:
            raise RequestError(f"{name}: a score needs criteria, a list of 2 to 255 levels, lowest first")
        return [(level, None) for level in criteria]
    raise RequestError(f"{name}: the type must be choice, noul or score, not {kind!r}")


def confidence(p):
    """How far the best option is above pure chance: 0 is a guess, 1 is certain."""
    return 1.0 if len(p) == 1 else max(0.0, (max(p) - 1 / len(p)) / (1 - 1 / len(p)))


def decide(request):
    """Same request and answer as Jev and pplx-decider, for text."""
    if not isinstance(request, dict) or "state" not in request or not isinstance(request.get("questions"), dict) or not request["questions"]:
        raise RequestError('The request needs "state" and "questions"')
    if request.get("images") or request.get("assets"):
        raise RequestError("This model reads text only")
    state = request["state"] if isinstance(request["state"], str) else json.dumps(request["state"], ensure_ascii=False)
    questions = request["questions"]
    options = {name: _options(name, q) for name, q in questions.items()}
    told = [(q.get("instructions") or name.replace("_", " "), options[name], state, q["type"]) for name, q in questions.items()]
    probs, tokens = probabilities(told)
    answers = {}
    for (name, q), p in zip(questions.items(), probs):
        names = [n for n, _ in options[name]]
        if q["type"] == "choice":
            answers[name] = {"type": "choice", "choice": names[p.index(max(p))], "confidence": confidence(p), "probabilities": dict(zip(names, p))}
        elif q["type"] == "noul":
            answers[name] = {"type": "noul", "noul": p[0]}
        else:
            answers[name] = {"type": "score", "score": sum(i * x for i, x in enumerate(p)), "confidence": confidence(p),
                             "probabilities": {str(i): x for i, x in enumerate(p)}, "legend": {str(i): n for i, n in enumerate(names)}}
    return {"model": "larisa-decider", "answers": answers, "usage": {"input_tokens": tokens, "output_tokens": 0}}


def serve(port):
    from http.server import BaseHTTPRequestHandler, HTTPServer

    class Handler(BaseHTTPRequestHandler):
        def do_POST(self):
            code, answer = 200, None
            try:
                if self.path != "/v1/systemone":
                    raise RequestError("Use POST /v1/systemone")
                answer = decide(json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0)))))
            except (RequestError, json.JSONDecodeError, AttributeError) as e:
                code, answer = 400, {"error": {"message": str(e), "type": "invalid_request_error"}}
            data = json.dumps(answer, ensure_ascii=False).encode()
            self.send_response(code)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def log_message(self, *a):
            pass  # messages of customers are never written to a log

    _load()
    print(f"ready: POST http://127.0.0.1:{port}/v1/systemone", flush=True)
    HTTPServer(("127.0.0.1", port), Handler).serve_forever()


if __name__ == "__main__":
    serve(int(sys.argv[1]) if len(sys.argv) > 1 else 8092)
