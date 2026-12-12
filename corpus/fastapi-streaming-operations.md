# Streaming & Rate Limiting in FastAPI Production Services

## Server-Sent Events (SSE) Protocol
Neptune streams execution telemetry and answer tokens over a single `POST /api/chat/stream` HTTP connection using `text/event-stream`. Emitting the initial `node_start` event immediately upon request validation ensures the UI displays live feedback in under 200ms (time-to-first-event), well before retrieval or token generation finishes.

### Structured Event Contract
Each SSE frame carries a typed JSON payload:
- `node_start`: `{ "node": "router" | "retrieve" | "grader" | "rewrite" | "web_search" | "generate" | "guard", "label": "..." }`
- `node_end`: `{ "node": "...", "latency_ms": 42, "detail": { ... } }`
- `token`: `{ "text": "..." }`
- `citations`: `{ "items": [ ... ] }`
- `done`: `{ "thread_id": "...", "grounded": true, "total_latency_ms": 840, "steps": 4 }`
- `error`: `{ "message": "..." }`

## IP-Based Sliding Window Rate Limiter
Public demo deployments protect LLM and embedding budgets using an in-memory or Redis-backed sliding window rate limiter keyed by client IP (`X-Forwarded-For` aware when behind a reverse proxy).
- Default limit: `30` requests per `60` seconds per IP on `/api/chat/stream` and `/api/documents`.
- Exceeding the limit returns `HTTP 429 Too Many Requests` with a `Retry-After` header.

## Database Connection Pooling
SQLAlchemy 2.0 async/sync engines configure `pool_size=10`, `max_overflow=20`, and `pool_pre_ping=True` so transient PostgreSQL restarts or idle socket drops never poison request handlers.
