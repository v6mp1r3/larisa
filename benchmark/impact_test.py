"""Impact test: how fast is Larisa, how many customers can one computer serve, how much does she do alone,
and does every scam reach a person? It measures the running server, end to end, offline.

Run it against a SEPARATE server with a temporary database, so no test chat reaches the real operator console:

    DEMO_STUB_MODE=0 DEMO_DB_PATH=/tmp/impact.db .venv/bin/uvicorn backend.main:app --port 8011
    .venv/bin/python benchmark/impact_test.py --base http://127.0.0.1:8011 --pid <uvicorn pid>

What it does (about 10 minutes):
  1. Text: each of our 115 bank phrases, in mixed, Romanian and Russian, in its own chat. Time, outcome, mistakes, scams.
  2. Voice: 40 Romanian phrases spoken by a synthetic voice (Piper "Raluca"), sent as audio. Time, words wrong, department.
     Then a 30-second message made of several phrases.
  3. Load: 1 to 16 customers writing at once, and 1 to 4 sending audio at once.
  4. The server: memory, and whether it holds any connection to another computer.

The synthetic voice is clean and in Romanian only, so the speech numbers are better than real speech will be.
"""
import argparse
import io
import json
import re
import statistics
import subprocess
import sys
import time
import wave
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import requests

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

QUESTIONS = json.loads((ROOT / "benchmark" / "questions.json").read_text(encoding="utf-8"))
ANSWERS = json.loads((ROOT / "benchmark" / "answers.json").read_text(encoding="utf-8"))
TIMEOUT = 120


def pct(values: list[float], p: float) -> float:
    if not values:
        return float("nan")
    s = sorted(values)
    return s[min(len(s) - 1, round(p / 100 * (len(s) - 1)))]


def summary(ms: list[float]) -> dict:
    return {"n": len(ms), "p50_ms": round(pct(ms, 50)), "p95_ms": round(pct(ms, 95)), "max_ms": round(max(ms)) if ms else None}


def phrases(kind: str) -> list[tuple[str, str]]:
    """(text, right department) of one test set."""
    return [(text, ANSWERS[kind][qid][1]) for qid, text in QUESTIONS[kind]["items"]]


def new_chat(base: str) -> tuple[requests.Session, str]:
    client = requests.Session()  # its own cookies: its own customer
    r = client.post(f"{base}/api/sessions", json={}, timeout=TIMEOUT)
    r.raise_for_status()
    return client, r.json()["id"]


def send_text(base: str, text: str) -> tuple[float, dict]:
    client, sid = new_chat(base)
    t0 = time.perf_counter()
    r = client.post(f"{base}/api/sessions/{sid}/text", json={"text": text}, timeout=TIMEOUT)
    ms = (time.perf_counter() - t0) * 1000
    r.raise_for_status()
    client.close()
    return ms, r.json()


def outcome(turn: dict) -> str:
    """person: the chat now waits for a person. asked: Larisa asked a question. auto: she answered."""
    action = turn["customer_message"].get("action")
    if action == "human" or turn["session"]["status"] == "escalated":
        return "person"
    return "asked" if action == "clarify" else "auto"


# ---- 1. text ----
def test_text(base: str) -> dict:
    out: dict = {"sets": {}}
    all_ms: list[float] = []
    for kind in ("bank_mixed", "bank_ro", "bank_ru"):
        rows = []
        for text, label in phrases(kind):
            ms, turn = send_text(base, text)
            all_ms.append(ms)
            rows.append({"label": label, "outcome": outcome(turn), "dept": turn["customer_message"].get("department"), "fraud": turn["session"]["fraud_flag"], "ms": ms})
        auto = [r for r in rows if r["outcome"] == "auto"]
        wrong_auto = [r for r in auto if r["dept"] != r["label"]]
        scams = [r for r in rows if r["label"] == "FRAUD"]
        quiet = [r for r in rows if r["label"] != "FRAUD"]
        out["sets"][kind] = {
            "messages": len(rows),
            "answered_by_larisa": len(auto),
            "answered_wrong": len(wrong_auto),
            "asked_a_question": sum(r["outcome"] == "asked" for r in rows),
            "sent_to_a_person": sum(r["outcome"] == "person" for r in rows),
            "scams": len(scams),
            "scams_sent_to_a_person": sum(r["outcome"] == "person" for r in scams),
            "scams_missed": sum(r["outcome"] != "person" for r in scams),
            "false_fraud_alarms": sum(r["fraud"] for r in quiet),
            "right_department": sum(r["dept"] == r["label"] for r in rows),
            "latency": summary([r["ms"] for r in rows]),
        }
    out["latency_all"] = summary(all_ms)
    return out


# ---- 2. voice ----
def wav_seconds(data: bytes) -> float:
    with wave.open(io.BytesIO(data)) as w:
        return w.getnframes() / w.getframerate()


def join_wavs(parts: list[bytes]) -> bytes:
    buf = io.BytesIO()
    with wave.open(io.BytesIO(parts[0])) as first:
        params = first.getparams()
    with wave.open(buf, "wb") as out:
        out.setparams(params)
        for p in parts:
            with wave.open(io.BytesIO(p)) as w:
                out.writeframes(w.readframes(w.getnframes()))
    return buf.getvalue()


def send_voice(base: str, wav: bytes) -> tuple[float, dict]:
    client, sid = new_chat(base)
    t0 = time.perf_counter()
    r = client.post(f"{base}/api/sessions/{sid}/voice", files={"audio": ("clip.wav", wav, "audio/wav")}, timeout=TIMEOUT)
    ms = (time.perf_counter() - t0) * 1000
    client.close()
    r.raise_for_status()
    return ms, r.json()


def test_voice(base: str, n: int = 40) -> tuple[dict, list[bytes]]:
    from backend.tts import synthesize_romanian_wav
    from speech.score import errors

    rows, clips, word_err, words = [], [], 0, 0
    for text, label in phrases("bank_ro")[:n]:
        wav = synthesize_romanian_wav(text)
        clips.append(wav)
        secs = wav_seconds(wav)
        ms, turn = send_voice(base, wav)
        cm = turn["customer_message"]
        e = errors(text, cm["raw_text"])
        word_err += e[0]
        words += e[1]
        rows.append({"secs": secs, "ms": ms, "stt_ms": cm.get("stt_ms") or 0, "route_ms": cm.get("route_ms") or 0, "right": cm.get("department") == label, "label": label, "outcome": outcome(turn)})
    secs_all = sum(r["secs"] for r in rows)
    res = {
        "clips": len(rows),
        "audio_seconds_total": round(secs_all, 1),
        "audio_seconds_mean": round(secs_all / len(rows), 1),
        "words_wrong_percent": round(100 * word_err / words, 1),
        "right_department": sum(r["right"] for r in rows),
        "answered_by_larisa": sum(r["outcome"] == "auto" for r in rows),
        "sent_to_a_person": sum(r["outcome"] == "person" for r in rows),
        "latency": summary([r["ms"] for r in rows]),
        "stt_ms_p50": round(pct([r["stt_ms"] for r in rows], 50)),
        "route_ms_p50": round(pct([r["route_ms"] for r in rows], 50)),
        "seconds_of_work_per_second_of_audio": round(sum(r["ms"] for r in rows) / 1000 / secs_all, 3),
    }
    # one 30-second message
    long_wav = join_wavs(clips[:7])
    long_secs = wav_seconds(long_wav)
    times = [send_voice(base, long_wav)[0] for _ in range(3)]
    res["long_message"] = {"audio_seconds": round(long_secs, 1), "latency_ms": [round(t) for t in times], "seconds_of_work_per_second_of_audio": round(statistics.mean(times) / 1000 / long_secs, 3)}
    return res, clips


# ---- 3. load ----
def load_text(base: str, customers: int, each: int = 6) -> dict:
    texts = [t for t, _ in phrases("bank_mixed")]

    def one(i: int) -> list[float]:
        return [send_text(base, texts[(i * each + k) % len(texts)])[0] for k in range(each)]

    t0 = time.perf_counter()
    with ThreadPoolExecutor(customers) as pool:
        lat = [x for chunk in pool.map(one, range(customers)) for x in chunk]
    wall = time.perf_counter() - t0
    return {"customers": customers, "messages": len(lat), "wall_s": round(wall, 1), "messages_per_minute": round(len(lat) / wall * 60), **summary(lat)}


def load_voice(base: str, clips: list[bytes], customers: int, each: int = 2) -> dict:
    def one(i: int) -> list[float]:
        return [send_voice(base, clips[(i * each + k) % len(clips)])[0] for k in range(each)]

    secs = sum(wav_seconds(clips[(i * each + k) % len(clips)]) for i in range(customers) for k in range(each))
    t0 = time.perf_counter()
    with ThreadPoolExecutor(customers) as pool:
        lat = [x for chunk in pool.map(one, range(customers)) for x in chunk]
    wall = time.perf_counter() - t0
    return {"customers": customers, "messages": len(lat), "wall_s": round(wall, 1), "audio_seconds_per_second": round(secs / wall, 2), **summary(lat)}


# ---- 4. the server ----
def server_facts(pid: int) -> dict:
    rss_kb = int(subprocess.run(["ps", "-o", "rss=", "-p", str(pid)], capture_output=True, text=True).stdout.strip() or 0)
    sockets = subprocess.run(["lsof", "-nP", "-a", "-p", str(pid), "-i"], capture_output=True, text=True).stdout.splitlines()[1:]
    outside = [s for s in sockets if "ESTABLISHED" in s and not re.search(r"->(127\.0\.0\.1|\[::1\]|localhost)", s)]
    return {"memory_gb": round(rss_kb / 1024 / 1024, 2), "open_sockets": len(sockets), "connections_to_other_computers": len(outside), "details": outside[:5]}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", default="http://127.0.0.1:8011")
    ap.add_argument("--pid", type=int, required=True, help="process id of the server, to read its memory and connections")
    ap.add_argument("--out", default=str(ROOT / "benchmark" / "results" / "impact.json"))
    args = ap.parse_args()

    result: dict = {"date": time.strftime("%Y-%m-%d"), "base": args.base}
    print("1/4 text ...", flush=True)
    result["text"] = test_text(args.base)
    print(json.dumps(result["text"]["latency_all"]), flush=True)
    print("2/4 voice ...", flush=True)
    result["voice"], clips = test_voice(args.base)
    print(json.dumps(result["voice"], ensure_ascii=False), flush=True)
    print("3/4 load ...", flush=True)
    result["load_text"] = []
    for n in (1, 2, 4, 8, 16):
        result["load_text"].append(load_text(args.base, n))
        print(result["load_text"][-1], flush=True)
    short = [c for c in clips if wav_seconds(c) < 8][:8] or clips[:8]
    result["load_voice"] = []
    for n in (1, 2, 4):
        result["load_voice"].append(load_voice(args.base, short, n))
        print(result["load_voice"][-1], flush=True)
    print("4/4 server ...", flush=True)
    result["server"] = server_facts(args.pid)
    print(result["server"], flush=True)

    Path(args.out).parent.mkdir(parents=True, exist_ok=True)
    Path(args.out).write_text(json.dumps(result, ensure_ascii=False, indent=1), encoding="utf-8")
    print("written", args.out)


if __name__ == "__main__":
    main()
