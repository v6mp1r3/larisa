"""The demo page, served on this computer only. No internet needed.

    .venv/bin/python demo/server.py           the real models
    python3 demo/server.py --fake             fixed answers, no models needed

Then open http://localhost:8000
"""
import json
import sys
import tempfile
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))

from cleanup.normalize import normalize  # noqa: E402

if "--fake" in sys.argv:
    from stubs import route, transcribe
else:
    from router.route import route
    from speech.transcribe import load, transcribe

FAKE = {"transcribe": transcribe.__module__ == "stubs", "route": route.__module__ == "stubs"}
MAX_BYTES = 10_000_000  # about five minutes of 16 kHz mono audio


class Handler(BaseHTTPRequestHandler):
    def reply(self, status, body, kind="application/json"):
        data = body if isinstance(body, bytes) else json.dumps(body, ensure_ascii=False).encode()
        self.send_response(status)
        self.send_header("Content-Type", f"{kind}; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(data)

    def local(self):
        """Refuse requests that reached us under another host name."""
        return self.headers.get("Host", "").split(":")[0] in ("localhost", "127.0.0.1")

    def do_GET(self):
        if not self.local() or self.path not in ("/", "/info"):
            return self.reply(404, {"error": "not found"})
        if self.path == "/info":
            return self.reply(200, {"fake": FAKE})
        self.reply(200, (HERE / "index.html").read_bytes(), "text/html")

    def do_POST(self):
        length = int(self.headers.get("Content-Length") or 0)
        kind = self.headers.get("Content-Type", "")
        wanted = {"/transcribe": "audio/wav", "/route": "application/json"}.get(self.path)
        if not self.local() or kind != wanted or not 0 < length <= MAX_BYTES:
            return self.reply(400, {"error": "bad request"})
        body = self.rfile.read(length)
        try:
            if self.path == "/transcribe":
                # The recording exists only while it is being transcribed.
                with tempfile.TemporaryDirectory() as folder:
                    wav = Path(folder) / "speech.wav"
                    wav.write_bytes(body)
                    return self.reply(200, transcribe(str(wav)))
            data = json.loads(body)
            cleaned, also = normalize(data["text"]), data.get("also") or ""
            if not cleaned:
                return self.reply(400, {"error": "no text"})
            start = time.perf_counter()
            result = route(cleaned, also) if also else route(cleaned)
            self.reply(200, {**result, "cleaned": cleaned, "seconds": time.perf_counter() - start})
        except Exception as error:  # show the failure on the page instead of dropping the request
            self.log_error("%r", error)
            self.reply(500, {"error": f"{type(error).__name__}: {error}"})


if __name__ == "__main__":
    numbers = [a for a in sys.argv[1:] if a.isdigit()]
    port = int(numbers[0]) if numbers else 8000
    if "--fake" not in sys.argv:
        print("Loading the models, about 20 seconds...", flush=True)
        load()
        route("test")
    print(f"Open http://localhost:{port}", flush=True)
    ThreadingHTTPServer(("127.0.0.1", port), Handler).serve_forever()
