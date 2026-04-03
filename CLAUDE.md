# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Running the Server

```bash
# LAN mode: first-time setup and start (creates venv, installs deps, generates mkcert cert, starts uvicorn)
bash setup.sh

# LAN mode: manual start after setup
cd backend
source .venv/bin/activate
uvicorn main:app --host 0.0.0.0 --port 8000 --ssl-keyfile key.pem --ssl-certfile cert.pem

# Remote deploy mode: launchd entrypoint
bash deploy/run_server.sh
```

- Server runs at `https://localhost:8000` (Mac) and `https://<LAN-IP>:8000` (iPhone)
- iPhone requires mkcert CA profile installed once — see `setup.sh` output for instructions
- `setup.sh` must be re-run if the LAN IP changes (regenerates TLS cert)
- Remote deploy mode keeps uvicorn on `http://127.0.0.1:8000` and expects Tailscale Serve to provide HTTPS externally
- Remote deploy mode should use launchd (`com.irene.english-study`) rather than direct foreground `uvicorn` runs

## /init (Current Ops Snapshot: 2026-04-03)

Verified runtime/deploy configuration on this machine:

- **App service (launchd)**: `com.irene.english-study`
- **App working tree**: `/Users/irene/apps/english-study`
- **Bare deploy repo**: `/Users/irene/deploy/english-study.git`
- **Deploy command**: `git push macmini main`
- **Uvicorn bind**: `127.0.0.1:8000` (HTTP only, local loopback)
- **Health check**: `GET /healthz` at `http://127.0.0.1:8000/healthz`
- **Primary runtime DB**: `/Users/irene/Library/Application Support/english-study/sentences.db`
- **Fallback DB (dev/local only)**: `backend/sentences.db`
- **Tailscale daemon (launchd)**: `com.irene.tailscaled-userspace`
- **Tailscale socket**: `/tmp/tailscale-user/tailscaled.sock`
- **Tailscale Serve**: `https://yujisuui-macmini.tail69f174.ts.net` -> `http://127.0.0.1:8000` (`tailnet only`)
- **Current tailnet IPv4**: `100.103.9.34`

Quick verification commands:

```bash
launchctl list | rg 'com.irene.english-study|com.irene.tailscaled-userspace'
tailscale --socket=/tmp/tailscale-user/tailscaled.sock serve status
curl -fsS http://127.0.0.1:8000/healthz
```

## Architecture

Single-file backend + single-file frontend. No build step.

```
backend/
  main.py          # FastAPI app — all API routes
  static/index.html  # Entire PWA frontend (vanilla JS, ~1000 lines)
  sentences.db     # SQLite fallback for local/dev when DB_PATH is unset
  requirements.txt
setup.sh           # Full setup + server start script
deploy/            # Git push deployment helpers (launchd + bare repo hook)
```

### Backend (`main.py`)

- **Startup**: `lifespan` context manager loads `WhisperModel("small", device="cpu", compute_type="int8")` once at boot — takes ~10s. All `/transcribe*` and `/quiz/check` routes return 503 until ready.
- **Database**: `DB_PATH` env var takes priority; otherwise backend-local `sentences.db` is used. `init_db()` runs on every startup. It creates tables if missing and runs additive column migrations (safe to re-run). All timestamps use `datetime('now')` (UTC).
- **Two SQLite tables**:
  - `sentences(id, english, korean, category, created_at)`
  - `quiz_history(id, sentence_id, user_text, score, is_correct, created_at)`
- **Scoring**: `score_similarity()` averages SequenceMatcher character ratio + word overlap ratio → 0–100. Threshold ≥75 = correct.
- **Static files**: mounted last at `/` so API routes take priority.
- **Health check**: `GET /healthz` returns `{"ok": true, "whisper_ready": ...}` for launchd and deploy verification

### Frontend (`static/index.html`)

Single HTML file with inline CSS and JS. Five tabs: 등록, 목록, 퀴즈, 히스토리, 캘린더.

Key JS patterns:
- `apiFetch(path, opts)` — wraps `fetch`, throws on non-2xx, returns null for 204
- `createRecorder(onResult)` — factory returning `{start(), stop()}`. Prefers `audio/webm;codecs=opus`; Safari falls back to `audio/mp4`. Calls `onResult(blob, mimeType)` on stop.
- `transcribeBlob(blob, mimeType, langCode)` — POSTs to `/transcribe` with FormData
- `wordDiff(userText, answerText)` — LCS-based diff returning HTML strings with wrong words underlined in red
- `switchTab(name)` — shows/hides sections and triggers data loads (`loadList`, `loadHistory`, `loadCalendar`)
- `calStats` — module-level object holding `{ "YYYY-MM-DD": {sentences, quizzes, avg_score} }` for the calendar

### API Routes

| Method | Path | Purpose |
|---|---|---|
| POST | `/transcribe` | STT for single language (form: `audio`, `language?`) |
| GET | `/healthz` | Deployment/uptime probe |
| POST | `/transcribe/multi` | STT for mixed KO/EN; returns `{pairs: [{korean, english}]}` |
| GET | `/sentences` | List all sentences (newest first) |
| POST | `/sentences` | Create sentence |
| PUT | `/sentences/{id}` | Partial update |
| DELETE | `/sentences/{id}` | Delete |
| GET | `/categories` | Distinct non-empty categories |
| GET | `/quiz/next` | Random sentence `{id, korean}` |
| POST | `/quiz/check` | Grade answer (form: `sentence_id`, `audio`); saves to quiz_history |
| GET | `/quiz/history` | Wrong attempts grouped by sentence, sorted by wrong_count DESC |
| GET | `/calendar/stats` | `?year=&month=` → `{"YYYY-MM-DD": {sentences?, quizzes?, avg_score?}}` |

## Key Constraints

- **Fully offline** — no external API calls at runtime. Whisper model downloads from HuggingFace on first `WhisperModel()` call, then cached locally.
- **HTTPS required** — iPhone Safari blocks `getUserMedia` over HTTP. The mkcert cert must cover the current LAN IP; if IP changes, re-run `setup.sh`.
- **Remote deploy mode** — do not expose uvicorn directly; keep it on `127.0.0.1` and let Tailscale Serve terminate HTTPS
- **fastapi==0.95.2** — pinned because newer FastAPI versions require `email-validator` as a dependency which was undesirable. Do not upgrade without testing.
- **`vad_filter=True`** on all `whisper_model.transcribe()` calls — prevents `RuntimeWarning: divide by zero` from silence in audio.
