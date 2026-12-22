# Tech Stack

Technology choices for the offline Moldovan Romanian-Russian bank routing demo (XMAS FAF Hackathon 2026 — Sigmoid challenge). Everything runs locally on the Main Mac (M1 Pro, 32 GB). This page describes what is built as of 20 December 2026.

## 1. Stack Summary

| Layer | Technology | Version / Runtime | Role |
|---|---|---|---|
| **Backend API** | Python + FastAPI + Uvicorn | Python 3.11+ | REST API, WebSockets, static frontend serving, in-process ML calls |
| **Frontend UI** | React + Vite + TypeScript | Node 20+ (build time only) | Customer View (`/`) and Operator View (`/operator`) |
| **UI Styling** | Tailwind CSS + our own components and icons | Bundled locally | Clean banking aesthetic with zero external CDNs |
| **Audio Bridge** | Browser `MediaRecorder` + `ffmpeg` CLI | System `ffmpeg` | Captures mic audio in browser, converts to 16 kHz mono WAV on backend |
| **Database** | SQLite (WAL mode) via `sqlite3` | Built into Python | Local persistence for sessions, messages, and audit logs |
| **Speech-to-Text** | Two LoRA-trained Whisper large-v3-turbo models (A from Whisper, B from FraPiz) that write together | PyTorch + Transformers + PEFT (MPS) | Offline transcription (`speech/transcribe.py`, `speech/joint.py`). Fallback: FraPiz + Parakeet v3 merged by rules |
| **Text Cleanup** | Pure Python (`unicodedata`, regex, word dictionary) | Standard library | `cleanup/normalize.py` (NFC, `ș ț`, Latin-Russian -> Cyrillic) |
| **Decision Model** | Our own: BGE-M3 with the top 12 of 24 layers and the decision layer trained by us (151 million numbers) | PyTorch + Transformers (MPS / CPU) | Offline 8-department classification + probabilities (`router/route.py`, `router/own.py`). Backup: frozen BGE-M3 + scikit-learn |
| **Teacher, training only** | Qwen3.6-27B, 4-bit | LM Studio (MLX) for writing, llama.cpp for judging | Wrote and judged the training messages offline (`router/teach/`). Not used while the demo runs |

## 2. Why Each Choice Fits This Hackathon

### Backend: FastAPI + Uvicorn (Single Local Process)

- **Zero IPC overhead:** Because `speech/`, `cleanup/`, and `router/` are Python modules, FastAPI imports and calls them in-process. Models load once at startup and remain warm in the M1 Pro's 32 GB unified memory.
- **Native WebSockets:** Supports real-time push between the Customer View and Operator View (takeover banners, live resumes, fraud alerts, operator replies) without adding Redis or a separate message broker.
- **Automatic OpenAPI docs:** FastAPI generates `/docs` automatically, giving the UI teammate a live interactive contract to test against from hour 1.

### Frontend: React + Vite + TypeScript + Tailwind

- **Few dependencies:** only React at run time. Components, icons and patterns are our own.
- **100% offline at demo time:** `npm run build` compiles everything—including icons—into static files in `frontend/dist/`, which FastAPI serves directly. No Node server or internet connection is needed during the jury demo.
- **Clean team boundary:** The UI developer works inside `frontend/` against documented JSON/WebSocket contracts and never needs to install PyTorch.

### Audio Pipeline: `MediaRecorder` + Backend `ffmpeg`

- **Browser compatibility:** Safari and Chrome on macOS record cleanly via `MediaRecorder` (`audio/webm;codecs=opus` or `audio/mp4`).
- **Exact contract match:** Converting audio on the backend with `ffmpeg -i input -ar 16000 -ac 1 -c:a pcm_s16le output.wav` guarantees `speech.transcribe(wav_path)` always receives the exact 16 kHz mono WAV format specified in `docs/plans/README.md`, with zero fragile WAV-encoding code in the browser.

### Database: SQLite (WAL Mode)

- **Zero operational overhead:** No Docker containers or background database daemons to break before a demo.
- **Fast enough for concurrent views:** Write-Ahead Logging (`PRAGMA journal_mode=WAL`) allows simultaneous reads from the Operator View while customer turns are being written.
- **Easy demo reset:** A single CLI command wipes and re-seeds the 2–3 background operator sessions before stepping on stage.

## 3. Hardware & Latency (tested on a MacBook Air (M1, 8 GB))

Measured on 20 December 2026, with the app's network access blocked, one message at a time. Several customers speaking at once has not been tested.

| Component | Target | Measured | Notes |
|---|---|---|---|
| Speech-to-text, 3 to 6 s of speech | `< 2,000 ms` | **14,000 to 20,000 ms** | both models together, synthetic voice; 27 s of speech takes about 27,000 ms |
| `cleanup.normalize()` + `route()`, typed text | `< 300 ms` | **36 to 85 ms** | 4 typed messages; 11 to 13 s right after a voice message, when memory is swapped |
| **Voice message on the website** | **~2.0–2.4 s** | **25–31 s** | from sending the recording to the reply, 3 to 6 s of speech, 4 runs, target missed |
| Memory of the whole server | ~5–7 GB | **up to 7.9 GB** | 7.0 GB after the test; includes compressed and swapped memory |

The server connects to nothing outside the computer.

## 4. Security & Offline Guarantees

- **Loopback-only binding:** Uvicorn listens only on `127.0.0.1:8000`.
- **Offline asset bundling:** CSS, JS, and icons are served from `frontend/dist/`, and the site uses the computer's own fonts. Zero Google Fonts or external CDN links.
- **Browser enforcement:** Strict `Content-Security-Policy` header (`default-src 'self'`) prevents external network calls.
- **Session & role isolation:** Separate `HttpOnly`, `SameSite=Lax` cookies for customer sessions and operator sessions.
- **Data hygiene:** Temporary WAV files are unlinked immediately after transcription; `backend/data/` and any local recordings are listed in `.gitignore`.

## 5. Development Workflow & Commands

### Backend (Smaller Mac with stubs, or Main Mac with live models)

```bash
# Create isolated environment
python3 -m venv .venv && source .venv/bin/activate
pip install -r backend/requirements.txt

# Run with stub ML adapters (no model downloads needed for UI work)
DEMO_STUB_MODE=1 uvicorn backend.main:app --host 127.0.0.1 --port 8000 --reload

# Run with the real models (see backend/README.md for what they need)
pip install -r router/requirements.txt -r speech/requirements.txt
git lfs pull                       # downloads the model files (or train one: python -m router.teach.train)
DEMO_STUB_MODE=0 uvicorn backend.main:app --host 127.0.0.1 --port 8000
```

### Frontend (Smaller Mac during development)

```bash
cd frontend
npm install
npm run dev        # Dev server proxies /api and /ws to 127.0.0.1:8000
npm run build      # Produces static dist/ served offline by FastAPI
```

## 6. Licensing Summary

| Component | Licence | Commercial Bank Readiness |
|---|---|---|
| FastAPI, Uvicorn, Pydantic, React, Vite, Tailwind | MIT / BSD | Ready for production |
| SQLite | Public Domain | Ready for production |
| `ffmpeg` (CLI invocation) | LGPL / GPL (external binary) | Ready for production |
| Whisper large-v3-turbo / BGE-M3 | MIT | Ready for production |
| Our decision model (from BGE-M3) | Ours | Learned from Qwen3.6-27B (Apache-2.0), BANKING77 and MASSIVE (CC BY 4.0, name the authors). 294 of our 480 situations were written by Claude Haiku: check its terms, or train with `--open-only` |
| Our model A (from Whisper) | Ours | Trained on our recordings, synthetic speech (Supertonic 3) and 347 ROMPAR clips. ROMPAR states **no licence**: ask its authors, or retrain without it, before commercial use |
| Our model B (from FraPiz) | FraPiz model: Apache-2.0; its training recordings: non-commercial | **Hackathon demo only** |
| FraPiz dataset / WorldSpeech `ro_md` | Non-commercial | Not used directly. Keep out of a commercial build (per `docs/research/moldovan-speech-decision-tokenizer.md`) |
