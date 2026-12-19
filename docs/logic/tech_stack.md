# Tech Stack

Technology choices for the offline Moldovan Romanian-Russian bank routing demo (XMAS FAF Hackathon 2026 — Sigmoid challenge). Every component is chosen to run 100% locally on the Main Mac (M1 Pro, 32 GB), stay snappy during the live demo, and respect banking privacy and open-source licensing.

## 1. Stack Summary

| Layer | Technology | Version / Runtime | Role |
|---|---|---|---|
| **Backend API** | Python + FastAPI + Uvicorn | Python 3.11+ | REST API, WebSockets, static frontend serving, in-process ML calls |
| **Frontend UI** | React + Vite + TypeScript | Node 20+ (build time only) | Customer View (`/`) and Operator View (`/operator`) |
| **UI Styling** | Tailwind CSS + shadcn/ui + Lucide icons | Bundled locally | Clean banking aesthetic with zero external CDNs |
| **Audio Bridge** | Browser `MediaRecorder` + `ffmpeg` CLI | System `ffmpeg` | Captures mic audio in browser, converts to 16 kHz mono WAV on backend |
| **Database** | SQLite (WAL mode) via `sqlite3` / `aiosqlite` | Built into Python | Local persistence for sessions, messages, and audit logs |
| **Speech-to-Text** | Whisper large-v3-turbo / FraPiz / Parakeet v3 -> **MLX** | Apple Silicon (`mlx-whisper`) | Offline transcription (`speech/transcribe.py`) |
| **Text Cleanup** | Pure Python (`unicodedata`, regex, word dictionary) | Standard library | `cleanup/normalize.py` (NFC, `ș ț`, Latin-Russian -> Cyrillic) |
| **Decision Model** | BGE-M3 + scikit-learn (baseline) / GLiNER2.5-multi-Decide | PyTorch (MPS / CPU) | Offline 8-department classification + probabilities (`router/route.py`) |

## 2. Why Each Choice Fits This Hackathon

### Backend: FastAPI + Uvicorn (Single Local Process)

- **Zero IPC overhead:** Because `speech/`, `cleanup/`, and `router/` are Python modules, FastAPI imports and calls them in-process. Models load once at startup and remain warm in the M1 Pro's 32 GB unified memory.
- **Native WebSockets:** Supports real-time push between the Customer View and Operator View (takeover banners, live resumes, fraud alerts, operator replies) without adding Redis or a separate message broker.
- **Automatic OpenAPI docs:** FastAPI generates `/docs` automatically, giving the UI teammate a live interactive contract to test against from hour 1.

### Frontend: React + Vite + TypeScript + Tailwind (shadcn/ui)

- **Polished look fast:** `shadcn/ui` provides accessible, bank-grade primitives (cards, badges, drawers, alert banners, tables) that require minimal custom CSS.
- **100% offline at demo time:** `npm run build` compiles everything—including local fonts and icons—into static files in `demo/frontend/dist/`, which FastAPI serves directly. No Node server or internet connection is needed during the jury demo.
- **Clean team boundary:** The UI developer works inside `demo/frontend/` against documented JSON/WebSocket contracts and never needs to install PyTorch or MLX on the Smaller Mac.

### Audio Pipeline: `MediaRecorder` + Backend `ffmpeg`

- **Browser compatibility:** Safari and Chrome on macOS record cleanly via `MediaRecorder` (`audio/webm;codecs=opus` or `audio/mp4`).
- **Exact contract match:** Converting audio on the backend with `ffmpeg -i input -ar 16000 -ac 1 -c:a pcm_s16le output.wav` guarantees `speech.transcribe(wav_path)` always receives the exact 16 kHz mono WAV format specified in `docs/plans/README.md`, with zero fragile WAV-encoding code in the browser.

### Database: SQLite (WAL Mode)

- **Zero operational overhead:** No Docker containers or background database daemons to break before a demo.
- **Fast enough for concurrent views:** Write-Ahead Logging (`PRAGMA journal_mode=WAL`) allows simultaneous reads from the Operator View while customer turns are being written.
- **Easy demo reset:** A single CLI command wipes and re-seeds the 2–3 background operator sessions before stepping on stage.

## 3. Hardware & Latency Budget (Main Mac: M1 Pro, 32 GB)

Target end-to-end latency for a 5-second voice message on the Main Mac (estimates based on Plans 1 and 2; measure on the actual machine at hour 8):

| Component | Target Latency | Approximate RAM | Notes |
|---|---|---|---|
| `ffmpeg` transcode (5 s clip) | `< 50 ms` | Negligible | Temp file deleted immediately after STT |
| Speech-to-text (MLX Whisper turbo) | `< 2,000 ms` | ~2–4 GB | Plan 2 target: under 2 s for 5 s audio |
| `cleanup.normalize()` | `< 5 ms` | Negligible | Pure Python dictionary + NFC pass |
| Decision model (`route()`) | `< 300 ms` | ~1.5–2.5 GB | Plan 1 target: under 300 ms on Mac |
| Live resume + SQLite + WS push | `< 20 ms` | `< 50 MB` | Deterministic summary, no extra LLM |
| **Total (voice turn)** | **~2.0–2.4 s** | **~5–7 GB total** | Leaves > 20 GB headroom on 32 GB M1 Pro |
| **Total (direct text turn)** | **< 350 ms** | — | Skips audio bridge and STT |

## 4. Security & Offline Guarantees

- **Loopback-only binding:** Uvicorn listens only on `127.0.0.1:8000`.
- **Offline asset bundling:** All fonts (supporting Romanian `ș ț` and Cyrillic glyphs, e.g., Inter or Noto Sans bundled locally), CSS, JS, and icons are served from `demo/frontend/dist/`. Zero Google Fonts or external CDN links.
- **Browser enforcement:** Strict `Content-Security-Policy` header (`default-src 'self'`) prevents external network calls.
- **Session & role isolation:** Separate `HttpOnly`, `SameSite=Lax` cookies for customer sessions and operator sessions.
- **Data hygiene:** Temporary WAV files are unlinked immediately after transcription; `demo/data/*.db` and any local recordings are listed in `.gitignore`.

## 5. Development Workflow & Commands

### Backend (Smaller Mac with stubs, or Main Mac with live models)

```bash
# Create isolated environment
python3 -m venv .venv && source .venv/bin/activate
pip install fastapi "uvicorn[standard]" python-multipart aiosqlite pydantic

# Run with stub ML adapters (no model downloads needed for UI work)
DEMO_STUB_MODE=1 uvicorn demo.backend.main:app --host 127.0.0.1 --port 8000 --reload

# Run with real local ML models on the Main Mac
DEMO_STUB_MODE=0 uvicorn demo.backend.main:app --host 127.0.0.1 --port 8000
```

### Frontend (Smaller Mac during development)

```bash
cd demo/frontend
npm install
npm run dev        # Dev server proxies /api and /ws to 127.0.0.1:8000
npm run build      # Produces static dist/ served offline by FastAPI
```

## 6. Licensing Summary

| Component | Licence | Commercial Bank Readiness |
|---|---|---|
| FastAPI, Uvicorn, Pydantic, React, Vite, Tailwind, shadcn/ui | MIT | Ready for production |
| SQLite | Public Domain | Ready for production |
| `ffmpeg` (CLI invocation) | LGPL / GPL (external binary) | Ready for production |
| Whisper large-v3-turbo / BGE-M3 / GLiNER2.5-multi-Decide | MIT / Apache-2.0 | Ready for production |
| FraPiz dataset / WorldSpeech `ro_md` (if used in Plan 2) | Non-commercial | **Hackathon demo only** — exclude for a clean commercial build (per `docs/research/moldovan-speech-decision-tokenizer.md`) |
