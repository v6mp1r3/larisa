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

# Live mode (once speech/, cleanup/, router/ are present)
DEMO_STUB_MODE=0 uvicorn backend.main:app --host 127.0.0.1 --port 8000
```

Interactive OpenAPI docs: `http://127.0.0.1:8000/docs`

## 3. Reset & re-seed before the jury demo

```bash
python -m backend.db --reset
```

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
| `ROUTER_AUTO_THRESHOLD` | `0.65` | Minimum confidence for automatic routing |
| `DEMO_DB_PATH` | `backend/data/bank_demo.db` | Path to local SQLite database |
| `DEMO_SECRET_KEY` | random per run | HMAC secret for session cookies |
