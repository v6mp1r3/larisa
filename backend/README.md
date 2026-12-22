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
2. Our two decision models, stored with Git LFS (`git lfs pull` downloads them). Both need BGE-M3 in the local Hugging Face cache.
   - `router/system_one/model.safetensors` (307 MB): our Jev-style model, which chooses the department. Train it again with `python -m router.teach.system_one_train`.
   - `router/own/model.safetensors` (302 MB): our specialist for the 8 departments, which also guards against fraud. Train it again in about 4 minutes on an M1 Pro with `python -m router.teach.train`.
   To check the files: `shasum -a 256 router/own/model.safetensors router/system_one/model.safetensors` must give `44040b208477877c77ec1da6e6b7097a8ea305fd814fc5b67ec5563434e668a6` and `cd345eef0d0d6a3066227110495e3fc0dcc47e20edb421400b21efb9e426a3b8`.
   `DECISION_MODEL=own` uses only the specialist, which is more often right. Optional backup: `python -m router.train` once. It is used only if both files are missing, and the health page then shows `live (backup model)`.
3. The base Whisper and FraPiz models in the local Hugging Face cache. Our trained parts are in `speech/joint/`.

4. Larisa's voice (optional): `ro_RO-raluca-high.onnx` (114 MB, in Git LFS) and `ro_RO-raluca-high.onnx.json` in `backend/tts_models/`. `http://localhost:8000/api/tts/voices` must list `raluca`. Without them Larisa answers in text only.

If a model is missing, live mode stops at start-up and says which one. It never falls back to stubs, so invented transcripts cannot appear in a live demo. `http://localhost:8000/api/health` must show `live` three times.

**What Larisa does with a message** (`backend/dialogue.py`, tests in `backend/test_dialogue.py`):

| Situation | Next step |
|---|---|
| Possible fraud, or the customer asks for a person | A person, at once. Nothing can overrule a fraud warning |
| The router is sure (`action` = `auto`) | A practical answer, with the buttons "S-a rezolvat, mersi" and "Vreau un operator". If there is no useful answer, Larisa asks what happened |
| The router is not sure | Larisa asks, with buttons for the likely topics. The next message is read together with the earlier ones. After two unclear answers a person is called |
| "Mersi, am reușit" | The conversation is closed (`resolved`). After a fraud warning it stays open for a person |

The official documents in `backend/knowledge/` are quoted only for information questions ("Cât e limita...?"), not for problems. Once a person is needed, the case stays open until an operator takes it or the customer says that it is solved. In the operator console, "Vorbește cu Larisa" means that nobody is needed so far.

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
