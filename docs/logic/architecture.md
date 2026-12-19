# System Architecture

Offline voice and text routing web application for the XMAS FAF Hackathon 2026 (Sigmoid challenge: "Sovereign AI on a budget"). Designed to run locally on the Main Mac (M1 Pro, 32 GB) with Wi-Fi disabled, connecting the three shared pipeline modules (`speech/`, `cleanup/`, `router/`) to a two-view banking interface.

## 1. High-Level Overview

```mermaid
flowchart LR
    C["Customer View (/)"] -->|REST + WS| API["FastAPI Server (127.0.0.1:8000)"]
    API -->|WS push| O["Operator View (/operator)"]
    O -->|Takeover + Reply| API
    API -->|Voice upload| AUD["Audio Bridge (ffmpeg -> 16 kHz WAV)"]
    AUD --> ML["Local ML Pipeline (transcribe -> normalize -> route)"]
    API -->|Direct text| ML
    ML --> API
    API <--> DB["SQLite WAL + Audit Log"]
```

### Core Pipeline Contract

The web server imports the shared functions defined in `docs/plans/README.md` directly in-process:

| Stage | Module & Function | Input | Output |
|---|---|---|---|
| 1. Speech-to-text | `speech.transcribe(wav_path)` | 16 kHz mono WAV path | `{"text": str, "seconds": float}` |
| 2. Text cleanup | `cleanup.normalize(text)` | Raw transcript or typed text | Cleaned text (`ș ț`, known Latin-Russian words in Cyrillic) |
| 3. Decision model | `router.route(text)` | Cleaned text | `{"department": str, "probability": float, "all": {label: float}, "action": "auto" \| "human"}` |

From hour 0, `demo/backend/adapters.py` provides stub fallbacks when real model weights are not yet present, allowing frontend and backend development to run in parallel with model training.

## 2. Two-View Application Design

### Customer View (`/`)

The primary demo screen, styled as a local Moldovan bank web assistant.

- **Input modes:** Push-to-talk browser microphone (`MediaRecorder`) and direct text input.
- **Conversation feed:** Shows customer messages, assigned department agent responses, and live operator messages once escalated or taken over.
- **Manual transcript correction:** Every voice turn exposes an inline edit button (per Plan 3) so the presenter can fix a noisy-room transcription error and immediately re-run `normalize()` and `route()`.
- **Collapsible pipeline inspector:** Optional drawer for the jury showing raw transcript, normalized text, all 8 department probabilities, `auto`/`human` action, and per-stage latency (`stt_ms`, `route_ms`).

### Operator View (`/operator`)

The secondary demo screen showing supervisor oversight across concurrent sessions.

- **Multi-session grid:** Displays 2–3 pre-seeded realistic active sessions alongside the live demo session so the jury sees multiple department agents handling multiple customers at once.
- **Live resumes:** Each session card displays a continuously updated structured summary (`live_resume`) showing the customer alias, active department, top confidence scores, turn count, key issue snippet, and any escalation or fraud flags.
- **Fraud & escalation alerts:** Sessions where `action == "human"` or `P(FRAUD) >= 0.20` are pinned to the top with a priority indicator.
- **Human takeover:** Clicking **Takeover** switches `control_mode` from `"ai"` to `"human"`. While in `"human"` mode, new customer messages bypass automated department replies and stream directly to the operator console; operator replies stream live to the customer view. Clicking **Release** returns control to `"ai"`.

## 3. Routing, Escalation & Live Resume Rules

### Routing and Fraud Override

1. If `session.control_mode == "human"`, skip automated AI replies: store the message, run `transcribe()` if voice, update `live_resume`, and push to `/ws/operator`.
2. If `session.control_mode == "ai"`, run `normalize()` then `route()`.
3. Apply the safety rules from Plan 1:
   - **Fraud rule:** If `all["FRAUD"] >= 0.20` (tuned threshold), force `department = "FRAUD"`, `fraud_flag = true`, and `action = "human"` regardless of whether another label scored higher.
   - **Confidence threshold:** If the top probability is below the Tune-set threshold (targeting at most 5% errors among automatic answers), set `action = "human"`.
   - **Explicit human request:** If `department == "HUMAN"`, set `action = "human"`.
4. When `action == "auto"`, generate a deterministic, department-specific acknowledgement and next-step response (for example, card freeze confirmation flow for `CARD`, loan terms checklist for `CREDIT`) and log it as `sender = "ai_agent"`.
5. When `action == "human"`, set `session.status = "escalated"`, inform the customer a human specialist is joining, and emit an `escalation_alert` event over `/ws/operator`.

### Deterministic Live Resumes

To keep response times snappy and avoid loading an extra generative LLM into the M1 Pro's 32 GB memory alongside Whisper and the decision model, `live_resume` is computed deterministically after every turn from verified session data:

- **Format:** Active department + confidence, escalation/fraud status, language form detected, latest normalized customer request, and a compact bullet trail of prior turns.
- **Advantage:** Zero extra RAM, sub-millisecond computation, and zero risk of hallucinating account details or bank policies.

## 4. Local Database Schema (SQLite)

Stored at `demo/data/bank_demo.db` in WAL mode for concurrent reads and writes. This file is strictly gitignored.

### `sessions`

| Column | Type | Purpose |
|---|---|---|
| `id` | `TEXT PRIMARY KEY` | UUID for the conversation session |
| `customer_alias` | `TEXT NOT NULL` | Invented display label (e.g., `Client #104`) |
| `status` | `TEXT NOT NULL` | `active`, `escalated`, or `resolved` |
| `control_mode` | `TEXT NOT NULL` | `ai` or `human` |
| `department` | `TEXT` | Current assigned department code (`CARD`..`NONE`) |
| `fraud_flag` | `INTEGER NOT NULL` | `1` if fraud threshold triggered, else `0` |
| `live_resume` | `TEXT NOT NULL` | Auto-updated summary shown on the Operator View |
| `is_seeded` | `INTEGER NOT NULL` | `1` for pre-seeded background demo sessions, `0` for live |
| `created_at` | `TEXT NOT NULL` | ISO-8601 UTC timestamp |
| `updated_at` | `TEXT NOT NULL` | ISO-8601 UTC timestamp |

### `messages`

| Column | Type | Purpose |
|---|---|---|
| `id` | `TEXT PRIMARY KEY` | UUID for the message |
| `session_id` | `TEXT NOT NULL` | Foreign key to `sessions.id` |
| `sender` | `TEXT NOT NULL` | `customer`, `ai_agent`, or `operator` |
| `input_type` | `TEXT NOT NULL` | `voice` or `text` |
| `raw_text` | `TEXT NOT NULL` | Original STT transcript or typed message |
| `normalized_text` | `TEXT` | Output of `cleanup.normalize()` |
| `edited_text` | `TEXT` | Present if manually corrected in the UI |
| `department` | `TEXT` | Predicted department for this turn |
| `probability` | `REAL` | Top probability score |
| `all_scores_json` | `TEXT` | JSON map of all 8 department probabilities |
| `action` | `TEXT` | `auto` or `human` |
| `stt_ms` | `INTEGER` | Transcription duration in milliseconds (`NULL` for text) |
| `route_ms` | `INTEGER` | Cleanup + routing duration in milliseconds |
| `created_at` | `TEXT NOT NULL` | ISO-8601 UTC timestamp |

### `audit_events`

| Column | Type | Purpose |
|---|---|---|
| `id` | `TEXT PRIMARY KEY` | UUID for the audit record |
| `session_id` | `TEXT NOT NULL` | Foreign key to `sessions.id` |
| `actor` | `TEXT NOT NULL` | `system`, `customer`, or `operator` |
| `event_type` | `TEXT NOT NULL` | `routed`, `fraud_escalated`, `operator_takeover`, `operator_release`, `transcript_edited` |
| `details_json` | `TEXT NOT NULL` | Structured metadata (thresholds, previous vs. edited text, latencies) |
| `created_at` | `TEXT NOT NULL` | ISO-8601 UTC timestamp |

## 5. REST & WebSocket API Contract

### Customer Endpoints

| Method & Path | Purpose | Request / Response |
|---|---|---|
| `POST /api/sessions` | Start a new customer session | Returns `session_id`, sets HTTP-only customer session cookie |
| `GET /api/sessions/{id}` | Fetch session state and messages | Returns session metadata + ordered message list |
| `POST /api/sessions/{id}/voice` | Submit recorded audio | `multipart/form-data` (`audio` blob) -> converts to 16 kHz WAV -> returns customer message, routing breakdown, optional AI reply |
| `POST /api/sessions/{id}/text` | Submit direct text | `{"text": "..."}` -> returns customer message, routing breakdown, optional AI reply |
| `PATCH /api/messages/{msg_id}/transcript` | Correct a transcript manually | `{"edited_text": "..."}` -> re-runs `normalize()` + `route()`, updates session, logs audit event |

### Operator Endpoints (Protected by Operator Session Cookie)

| Method & Path | Purpose | Request / Response |
|---|---|---|
| `POST /api/operator/login` | Local operator authentication | `{"pin": "..."}` -> sets HTTP-only operator cookie |
| `GET /api/operator/sessions` | List all active sessions | Returns all sessions ordered by fraud/escalation priority + `live_resume` |
| `POST /api/operator/sessions/{id}/takeover` | Take control of a session | Flips `control_mode` to `"human"`, logs audit event, broadcasts to customer WS |
| `POST /api/operator/sessions/{id}/release` | Return session to AI routing | Flips `control_mode` to `"ai"`, logs audit event, broadcasts to customer WS |
| `POST /api/operator/sessions/{id}/reply` | Send human operator message | `{"text": "..."}` -> saves message, pushes live to customer WS |
| `GET /api/health` | Offline readiness check | Returns loaded model names, stub vs. live status, and DB health |

### WebSocket Channels

- **`WS /ws/customer/{session_id}`**: Pushes `operator_joined`, `operator_left`, `operator_message`, and `status_update` events to the customer browser.
- **`WS /ws/operator`**: Pushes `session_created`, `message_added`, `resume_updated`, `escalation_alert`, and `control_mode_changed` events to the operator console.

## 6. Security & Privacy Architecture

Designed around realistic banking constraints while remaining practical for a local hackathon demo:

- **Air-gapped execution:** Server binds strictly to `127.0.0.1:8000` (no external network interfaces, zero third-party API calls). Because `localhost` is a secure browser context, `getUserMedia` microphone access works offline without self-signed TLS certificates.
- **Strict Content Security Policy (CSP):** FastAPI serves `Content-Security-Policy: default-src 'self'; connect-src 'self' ws://127.0.0.1:8000 ws://localhost:8000; media-src 'self' blob:` so the browser blocks any accidental outbound request.
- **Role isolation:** Customer cookies are scoped to their own `session_id`; operator routes require a separate HTTP-only operator cookie (`SameSite=Lax`). Customers cannot enumerate or read other sessions.
- **Ephemeral audio handling:** Uploaded voice blobs are transcoded to a temporary 16 kHz mono WAV file and deleted immediately inside a `finally` block after `transcribe(wav_path)` returns. Raw audio is never stored in SQLite or committed to Git.
- **Auditability & PII hygiene:** Every routing decision, transcript edit, fraud escalation, and human takeover is written to `audit_events`. A lightweight regex guard masks card-like 16-digit sequences before database persistence.

## 7. Repository Layout Alignment

Matches the branch and folder ownership rules in `Agent.md`:

```text
.
├── router/                  # Main Mac (router-speech branch): route(text)
├── speech/                  # Main Mac (router-speech branch): transcribe(wav_path)
├── cleanup/                 # Smaller Mac (cleanup-data-demo branch): normalize(text)
├── data/                    # Smaller Mac: synthetic training data (no audio committed)
└── demo/                    # Smaller Mac: web application
    ├── backend/
    │   ├── main.py          # FastAPI app, static file serving, security headers
    │   ├── adapters.py      # Imports speech/cleanup/router with hour-0 stub fallbacks
    │   ├── audio.py         # ffmpeg WebM/Opus -> 16 kHz mono WAV converter
    │   ├── db.py            # SQLite WAL connection, schema init, seed sessions
    │   ├── resume.py        # Deterministic live resume builder + fraud rules
    │   └── ws.py            # WebSocket connection manager (customer + operator)
    ├── frontend/            # React + Vite + TypeScript + Tailwind (builds to dist/)
    └── data/                # Gitignored local SQLite DB (bank_demo.db)
```
