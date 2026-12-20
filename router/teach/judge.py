"""Step 2: Qwen3.6-27B gives every message a probability for all 8 departments, offline, in llama.cpp.

    llama-server -m Qwen3.6-27B-Q4_K_M.gguf -c 1536 -ngl 99 -np 1 --port 8033 --jinja
    .venv/bin/python -m router.teach.judge            about 0.8 seconds per message on an M1 Pro

llama.cpp remembers our long instructions between messages; LM Studio needed 5 seconds per message for the same work.
The probabilities are read from the first word piece of the answer. They are what our model learns from.
"""
import csv
import json
import math
import random
import time
import urllib.request

from router.common import DEPARTMENTS, ROOT

OUT = ROOT / "out/decision/judged.jsonl"
PROMPT = ("You route messages for a bank in Moldova. Customers write in Romanian, Russian, or a mix of both, often in chat "
          "spelling. Choose exactly one department:\n" + "\n".join(f"{k}: {v}" for k, v in DEPARTMENTS.items()) +
          "\nRules for unclear cases: a blocked card is CARD. A certificate about a loan is CREDIT. A late salary is TRANSFER. "
          "A blocked app login is APP. A statement for an embassy is ACCOUNT. FRAUD wins over every other department."
          "\nAnswer with the department name only.")
FIRST = {"CARD": "CARD", "C": "CREDIT", "TRANSFER": "TRANSFER", "APP": "APP", "F": "FRAUD", "ACCOUNT": "ACCOUNT",
         "H": "HUMAN", "NONE": "NONE"}  # how Qwen's tokenizer starts each name


def judge(text):
    body = {"messages": [{"role": "system", "content": PROMPT}, {"role": "user", "content": text}], "max_tokens": 1,
            "temperature": 0, "logprobs": True, "top_logprobs": 20, "cache_prompt": True,
            "chat_template_kwargs": {"enable_thinking": False}}
    request = urllib.request.Request("http://127.0.0.1:8033/v1/chat/completions", data=json.dumps(body).encode(),
                                     headers={"Content-Type": "application/json"})
    answer = json.load(urllib.request.urlopen(request, timeout=300))
    p = dict.fromkeys(FIRST.values(), 0.0)
    for x in answer["choices"][0]["logprobs"]["content"][0]["top_logprobs"]:
        if x["token"].strip() in FIRST:
            p[FIRST[x["token"].strip()]] += math.exp(x["logprob"])
    total = sum(p.values())
    return {k: round(v / total, 4) for k, v in p.items()} if total > .5 else None


def sources():
    """Qwen's messages, our 480 situations (the mixed form; the other forms mean the same) and public questions."""
    rng = random.Random(8)
    read = lambda path: [json.loads(x) for x in (ROOT / path).read_text(encoding="utf-8").splitlines()]
    out = [{"source": "qwen", "text": x["text"], "asked_for": x["want"], "topic": x["topic"], "style": x["style"]}
           for x in read("out/decision/written.jsonl")]
    out += [{"source": "ours", "group_id": x["group_id"], "text": x["text"]} for x in read("data/messages.jsonl") if x["form"] == "mixed"]
    with open(ROOT / "out/bench/bank77_train.csv", encoding="utf-8") as f:  # downloads: see benchmark/build.py
        out += [{"source": "banking77", "text": t} for t in rng.sample([r["text"].strip() for r in csv.DictReader(f)], 800)]
    spoken = [x["utt"] for x in read("out/bench/ro-RO.jsonl") if x["partition"] == "train"]
    return out + [{"source": "massive", "text": t} for t in rng.sample(spoken, 150)]


def main():
    OUT.parent.mkdir(parents=True, exist_ok=True)
    done = {json.loads(x)["text"] for x in OUT.read_text(encoding="utf-8").splitlines()} if OUT.exists() else set()
    todo = [r for r in {r["text"]: r for r in sources()}.values() if r["text"] not in done]
    print(len(todo), "to judge", flush=True)
    start = time.time()
    with open(OUT, "a", encoding="utf-8") as f:
        for n, row in enumerate(todo, 1):
            f.write(json.dumps({**row, "p": judge(row["text"])}, ensure_ascii=False) + "\n")
            if n % 500 == 0:
                print(n, f"{(time.time() - start) / n:.2f} s each", flush=True)


if __name__ == "__main__":
    main()
