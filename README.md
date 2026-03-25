# Chatbot backend (layered FastAPI)

Production-oriented chat API: **stateless agents**, **Postgres-backed conversation history**, **Redis session locks** for multi-instance safety, and **idempotent** writes via `Idempotency-Key` and optional `client_message_id`.

## Assignment requirements — checklist

| Requirement | Status |
|-------------|--------|
| FastAPI `POST /chat` | Yes — `app/api/chat.py` |
| Layers: API, orchestration, agent, tool, service, integration, memory | Yes — under `app/` |
| `session_id` from client, continuity, concurrency-safe, multi-instance | Yes — Postgres + Redis lock (or local lock if `REDIS_URL` empty) |
| Stateless agents | Yes — history loaded per request; no checkpoint memory |
| Persistent history | Yes — `sessions` / `messages` in SQL (SQLite dev, Postgres prod) |
| Retries, idempotency, failure handling | Yes — `app/utils/retry.py`, idempotency table, 409/429 |
| Local vs production behavior | Yes — table below + `.env.example` |
| Migration without breaking frontend | Yes — same JSON body/response; Alembic for Postgres |
| **≥ 2–3 tools / use cases** | **Three** — see [Tools / use cases](#tools--use-cases-demonstrations) |
| Mock integrations (Zoho / Calendar style) | Yes — `app/integration/zoho_mock.py`, `app/integration/calendar_mock.py` |
| README: architecture, E2E flow, how to run | This file |

Docker is **not** required: run SQLite locally, or install/configure Postgres and Redis yourself (or use managed services).

## Architecture

### Layers

| Layer | Role |
|--------|------|
| **api** | HTTP: `POST /chat`, request/response schemas, dependency injection |
| **orchestration** | One turn: lock → idempotency → load history → agent → persist → idempotency record |
| **agent** | Stateless LLM loop (mock router by default; optional OpenAI tool calling) |
| **tool** | Callable capabilities registered in a `ToolRegistry` |
| **service** | Domain use cases (e.g. leave summary) |
| **integration** | External systems (Zoho/Calendar **mocked** here) |
| **memory** | Postgres conversation store + Redis (or local) per-session lock |

### Where Redis is used

- **Distributed lock per `session_id`** so that only one request mutates conversation state for that session at a time across **multiple API workers/instances**.
- Implementation: `SET chat:session_lock:{session_id} NX EX <ttl>` with safe release; TTL avoids deadlocks if a worker crashes.
- **Not** used as the source of truth for messages (avoids losing data if Redis is flushed).

### Where Postgres is used

- **Sessions** (`sessions`): internal UUID + client `session_id` (`external_session_id`), timestamps, optional metadata JSON.
- **Messages** (`messages`): append-only chat history (`role`, `content`, optional tool fields, `client_message_id` for deduplication).
- **Idempotency** (`idempotency_records`): hashed `Idempotency-Key` + session, request fingerprint, cached JSON response, `expires_at` for TTL cleanup.

This is the **durable** store for continuity, auditing, and horizontal scaling of **read/write** semantics.

### Retries, failures, idempotency

| Concern | Approach |
|---------|----------|
| **Transient DB/Redis errors** | Bounded exponential backoff in `app/utils/retry.py` (`max_retries`, `retry_base_delay_seconds`). |
| **Concurrent requests same session** | Redis lock → second request gets **429** with `Retry-After` (or waits if you switch to blocking acquire). |
| **Duplicate HTTP submit** | Header `Idempotency-Key`: same key + same body → **same response** from Postgres; same key + different body → **409**. |
| **Duplicate client message id** | Unique `(session_id, client_message_id)`; duplicate insert returns prior assistant reply (savepoint + lookup). |
| **Worker crash mid-request** | Lock TTL expires; client retries with same `Idempotency-Key` or `client_message_id` → no double charge in history. |

### Local development vs production

| | Local | Production |
|---|--------|------------|
| **Database** | SQLite file (`sqlite+aiosqlite:///./dev.db`), tables via `init_db()` | Postgres (`postgresql+asyncpg://...`), schema via **Alembic** |
| **Redis** | Optional empty `REDIS_URL` → **in-process** `asyncio.Lock` per session (single process only) | Set `REDIS_URL` for **cross-instance** locking |
| **Agent** | Mock keyword router (no API key) | Same, or set `OPENAI_API_KEY` for real tool calling |
| **Integrations** | In-memory mocks | Replace `integration/*` with real HTTP clients + secrets |

### Migration plan (keep frontend contract)

1. **No API break**: `POST /chat` body still has `session_id`, `message`, optional `client_message_id`; response shape unchanged.
2. **Backfill**: map existing SQLite `sessions` / messages into Postgres with the same `external_session_id` values.
3. **Deploy**: run `alembic upgrade head`; point all instances at the same `DATABASE_URL` and `REDIS_URL`.
4. **Rollout**: simplest is **big-bang** cutover with a short maintenance window or read-only mode during migration.

```mermaid
sequenceDiagram
    participant C as Client
    participant API as FastAPI /chat
    participant R as Redis lock
    participant P as Postgres
    participant A as Stateless agent

    C->>API: POST session_id, message, Idempotency-Key?
    API->>R: acquire lock(session_id)
    API->>P: idempotency hit? return cached
    API->>P: load messages (history)
    API->>A: run(user_message, history)
    A-->>API: reply (+ optional tool metadata)
    API->>P: append user + assistant rows
    API->>P: store idempotency record
    API->>R: release lock
    API-->>C: JSON reply
```

## End-to-end query flow

1. Client sends `session_id` (opaque string from your SPA/mobile app).
2. Orchestrator acquires a **session-scoped lock** (Redis or local).
3. If `Idempotency-Key` is present, return cached body when fingerprint matches; **409** if key reused with different body.
4. Resolve/create session row in Postgres; **load full message list** as read-only context.
5. **Agent runs statelessly** (no server-side checkpoint memory): output depends only on input + history + tools.
6. Persist user and assistant rows in one transaction; record idempotency payload.
7. Commit; release lock.

## How to run locally

```bash
cd chatbot
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env   
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

Examples:

```bash
curl -s http://127.0.0.1:8000/health
curl -s http://127.0.0.1:8000/chat \
  -H "Content-Type: application/json" \
  -d '{"session_id":"demo","message":"What is leave balance for emp-002?"}'
curl -s http://127.0.0.1:8000/chat \
  -H "Content-Type: application/json" \
  -d '{"session_id":"demo","message":"What is my schedule this week for emp-001?"}'
```

### Postgres + Redis (no Docker)

Install and run Postgres and Redis on your machine (or use managed services). Then:

```bash
export DATABASE_URL=postgresql+asyncpg://USER:PASSWORD@HOST:5432/DBNAME
export REDIS_URL=redis://HOST:6379/0
alembic upgrade head
uvicorn app.main:app --host 0.0.0.0 --port 8000
```

Do **not** rely on SQLite `init_db()` for this mode; use Alembic only.

## Tools / use cases (demonstrations)

Three separate tools are registered in `app/tool/__init__.py`:

| # | Tool | Use case | Integration |
|---|------|-----------|-------------|
| 1 | **`get_leave_balance`** | Employee / HR: **remaining annual and sick leave** for an id like `emp-001`. | Mock Zoho-style HR API — `integration/zoho_mock.py` |
| 2 | **`list_calendar_events`** | Calendar: **work-week schedule** (meetings, focus time, OOO) to support **PTO planning** — *“show my week before I request leave.”* | Mock calendar API — `integration/calendar_mock.py` (`fetch_week_schedule`, scenario docstring) |
| 3 | **`ping`** | Ops: **liveness / connectivity** check for the tool path. | No external system |

The **calendar** integration is intentionally explicit: module docstring + `SCENARIO_ANCHOR_WEEK_START` + rich `CalendarEvent` fields (location, attendees, type) so the demo scenario is obvious in code review.

## Project layout

```
app/
  api/            # routes, schemas
  orchestration/  # chat turn coordinator
  agent/          # stateless runner (mock or OpenAI)
  tool/           # registry + tool modules
  service/        # business services
  integration/    # external API mocks
  memory/         # Postgres store, Redis lock, idempotency helpers
  db/             # SQLAlchemy models, session
```

## Open questions (for a real rollout)

- **Authentication**: who owns a `session_id`—tie to user JWT or device id?
- **Retention / GDPR**: how long to keep `messages` and idempotency rows?
- **Encryption**: sensitive HR text at rest (Postgres TDE / column-level)?
- **Rate limits**: per user or per session (Redis token bucket)?
- **Observability**: trace id from client through agent and integration calls?

---

Python **3.9+** supported (3.11+ recommended). Publish to GitHub with `git init`, `git remote add origin …`, and `git push`.
