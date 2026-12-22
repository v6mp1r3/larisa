"""Ask "System One" decision models: text and options in, one probability per option out, no written answer.

    .venv/bin/python -m benchmark.run_system_one nvidia perplexity-ai/pplx-decider-v1.3      # hosted by NVIDIA, sends the questions online
    .venv/bin/python -m benchmark.run_system_one http://127.0.0.1:8091 d1-2B                 # a server on this computer

All of them speak the format that Jev introduced (POST /v1/systemone). They get the same category descriptions and rules
as every other model in this benchmark. Answers are saved as they arrive, so it can be stopped and continued.
"""
import json
import sys
import threading
import time
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

B = Path(__file__).parent
DL = B.parent / "out/bench"
Q = json.load(open((DL if (DL / "questions.json").exists() else B) / "questions.json", encoding="utf-8"))


def question(task):
    """The prompt of the other models, split into what this format wants: instructions, and options with descriptions."""
    lines = Q[task]["prompt"].split("\nAnswer with one line")[0].split("\n")
    described = dict(line.split(": ", 1) for line in lines if line.split(": ")[0] in Q[task]["labels"])
    rules = [line for line in lines if line.startswith("Rules for unclear cases")]
    first = lines[0].split(" Choose exactly one")[0]
    ask = "Which department should get this message?" if described else "Which category fits this message?"
    return {"type": "choice", "instructions": " ".join([first, ask, *rules]), "criteria": {x: described.get(x) for x in Q[task]["labels"]}}


def ask(url, headers, model, task, text):
    body = {"model": model, "state": text, "questions": {"route": question(task)}}
    request = urllib.request.Request(url, data=json.dumps(body).encode(), headers=headers | {"Content-Type": "application/json"})
    start = time.time()
    answer = json.load(urllib.request.urlopen(request, timeout=120))["answers"]["route"]
    return answer["probabilities"], round(time.time() - start, 3)


def main():
    where, model = sys.argv[1:3]
    headers, url, workers = {}, where.rstrip("/") + "/v1/systemone", 1
    if where == "nvidia":
        key = next(l.split("=", 1)[1].strip().strip("\"'") for l in open(B.parent / ".env") if l.startswith("NVIDIA_API_KEY"))
        headers, url, workers = {"Authorization": "Bearer " + key}, "https://integrate.api.nvidia.com/v1/systemone", 2
    out = DL / "system_one" / (model.split("/")[-1] + ".jsonl")
    out.parent.mkdir(parents=True, exist_ok=True)
    done = {(x["task"], x["id"]) for x in map(json.loads, open(out, encoding="utf-8"))} if out.exists() else set()
    todo = [(k, i, t) for k in Q for i, t in Q[k]["items"] if (k, i) not in done]
    lock, errors = threading.Lock(), []

    def one(item):
        task, i, text = item
        for attempt in range(8):
            if len(errors) > 60:
                return
            try:
                p, seconds = ask(url, headers, model, task, text)
            except urllib.error.HTTPError as e:
                if e.code != 429:
                    errors.append((task, e.code, e.read()[:300]))
                time.sleep(6 * (attempt + 1))
                continue
            except Exception as e:
                errors.append((task, repr(e)))
                time.sleep(3)
                continue
            with lock, open(out, "a", encoding="utf-8") as f:
                f.write(json.dumps({"task": task, "id": i, "p": {k: round(v, 5) for k, v in p.items()}, "s": seconds}) + "\n")
            return

    with ThreadPoolExecutor(workers) as pool:
        list(pool.map(one, todo))
    print(model, "answered", sum(1 for _ in open(out)) if out.exists() else 0, "of", sum(len(v["items"]) for v in Q.values()), "| errors", len(errors), errors[:3])


if __name__ == "__main__":
    main()
