# Backend Quickstart

FastAPI + SQLite + WebSockets backend for the Nistru Banca / Larisa Sovereign AI demo.

## 1. Install dependencies

```bash
python -m venv .venv
# Windows PowerShell:
.venv\Scripts\Activate.ps1
# macOS / Linux:
# source .venv/bin/activate

pip install -r backend/requirements.txt
cd frontend && npm install && npm run build && cd ..
```

For browser WebM/MP4 voice recordings, install `ffmpeg` (`brew install ffmpeg` on macOS or `winget install Gyan.FFmpeg` on Windows). Already-valid 16 kHz mono WAV uploads work without `ffmpeg`.

## 2. Run locally

```bash
# Stub mode (UI development without ML weights)
DEMO_STUB_MODE=1 uvicorn backend.main:app --host 127.0.0.1 --port 8000 --reload

# Live mode: the real speech, cleanup and routing models
DEMO_STUB_MODE=0 uvicorn backend.main:app --host 127.0.0.1 --port 8000
```

Then open `http://localhost:8000` (bank page) and `http://localhost:8000/operator` (operator console). The backend serves the built site, so `npm run dev` is not needed for the demo. After changing the frontend, run `npm run build` again.

**Live mode needs the models on the machine:**

1. `pip install -r router/requirements.txt -r speech/requirements.txt`
2. `python -m router.train` once, because the trained router file is not in git.
3. The base Whisper model in the local Hugging Face cache. Our trained parts are in `speech/joint/`.

If a model is missing, live mode stops at start-up and says which one. It never falls back to stubs, so invented transcripts cannot appear in a live demo. `http://localhost:8000/api/health` must show `live` three times.

**Sent to a person:** the router decides (`action`), and its limit is stricter than `ROUTER_AUTO_THRESHOLD`. Once a person is needed, the case stays open until an operator takes it.

Interactive OpenAPI docs: `http://127.0.0.1:8000/docs`

## 3. Reset & re-seed before the jury demo

```bash
DEMO_STUB_MODE=0 python -m backend.db --reset   # live mode: then restart the server
python -m backend.db --reset                    # practice mode
```

In live mode the three example clients (marked "exemplu") are invented people, but their department, score and time come from the real models when the server starts.

## 4. Run integration checks

```bash
python -m backend.test_integration
```

## 5. Environment variables

| Variable | Default | Purpose |
|---|---|---|
| `DEMO_STUB_MODE` | `1` | `1` uses realistic hour-0 stubs; `0` imports `speech/`, `cleanup/`, `router/` |
| `OPERATOR_PIN` | `2026` | Local PIN for `/api/operator/login` (corporate `@nistrubanca.md` email + password is also supported) |
| `ROUTER_FRAUD_THRESHOLD` | `0.20` | Minimum `P(FRAUD)` to trigger fraud escalation |
| `ROUTER_AUTO_THRESHOLD` | `0.65` | Extra minimum confidence for automatic routing, on top of the router's own limit |
| `DEMO_DB_PATH` | `backend/data/bank_demo.db`, or `bank_live.db` in live mode | Path to local SQLite database. Two files, so practice numbers never mix with real ones |
| `DEMO_SECRET_KEY` | random per run | HMAC secret for session cookies |
