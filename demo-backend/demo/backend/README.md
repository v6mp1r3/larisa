# Demo Backend Quickstart

Unzip this package into the root of your repository so `demo/backend/` sits alongside `router/`, `speech/`, and `cleanup/`.

## 1. Install dependencies

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -r demo-backend/demo/requirements.txt
cd frontend && npm install && npm run build && cd ..
```

Make sure `ffmpeg` is installed on macOS (`brew install ffmpeg`) for browser mic audio conversion.

## 2. Run locally

```bash
# Stub mode (for UI development without ML weights)
DEMO_STUB_MODE=1 PYTHONPATH=demo-backend .venv/bin/uvicorn demo.backend.main:app --host 127.0.0.1 --port 8000 --reload

# Live mode (on Main Mac once speech/, cleanup/, router/ are ready)
DEMO_STUB_MODE=0 PYTHONPATH=demo-backend .venv/bin/uvicorn demo.backend.main:app --host 127.0.0.1 --port 8000
```

Interactive OpenAPI docs for the UI teammate: `http://127.0.0.1:8000/docs`

## 3. Reset & re-seed before the jury demo

```bash
PYTHONPATH=demo-backend .venv/bin/python -m demo.backend.db --reset
```

## 4. Environment variables

| Variable | Default | Purpose |
|---|---|---|
| `DEMO_STUB_MODE` | `1` | `1` uses realistic hour-0 stubs; `0` imports `speech/`, `cleanup/`, `router/` |
| `OPERATOR_PIN` | `2026` | Local PIN for `/api/operator/login` |
| `ROUTER_FRAUD_THRESHOLD` | `0.20` | Minimum `P(FRAUD)` to trigger fraud escalation |
| `ROUTER_AUTO_THRESHOLD` | `0.65` | Minimum confidence for automatic routing |
| `DEMO_DB_PATH` | `demo/data/bank_demo.db` | Path to local SQLite database |
| `DEMO_SECRET_KEY` | random per run | HMAC secret for session cookies |
