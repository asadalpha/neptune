# Neptune

Self-correcting RAG engine and evaluation harness built with FastAPI, LangGraph, PostgreSQL (`pgvector`), and Next.js.

## Overview

Neptune combines dense vector similarity (`pgvector`) and sparse full-text search (`tsvector` / BM25) using Reciprocal Rank Fusion (`k = 60`), reranks candidates, and grades retrieval relevance inside a LangGraph state machine before generating cited answers. When retrieved evidence is weak, it rewrites the query (capped at 2 retries), optionally falls back to web search via Tavily, or refuses to answer if supporting evidence is missing.

## Request Flow

```mermaid
flowchart TD
    U["User Query or Upload"] -->|"POST /api/documents"| ING["Ingestion (PDF / MD / TXT)"]
    ING -->|"Chunk + Embed"| DB[("PostgreSQL pgvector + FTS / SQLite")]
    ING -->|"Dedicated Document Thread"| CHAT["POST /api/chat/stream (SSE)"]
    U -->|"Query + Scope + Web Toggle"| CHAT

    CHAT --> R["Router"]
    R -->|"direct_chat"| GEN["Generator"]
    R -->|"web_search"| WEB["Web Search (Tavily)"]
    R -->|"internal_rag / explain_doc"| RET["Hybrid Retrieve + Rerank"]

    RET --> GR["Relevance Grader"]
    GR -->|"Passed >= threshold"| GEN
    GR -->|"Low relevance & retry < 2"| RW["Query Rewriter"]
    RW --> RET
    GR -->|"Retries exhausted & 0 passed"| FB{"Web Fallback?"}
    FB -->|"Yes"| WEB
    FB -->|"No"| GD["Groundedness Guard"]

    WEB --> GEN
    GEN --> GD
    GD -->|"Grounded"| OUT["SSE citations + tokens + done"]
    GD -->|"Unsupported"| REF["Refusal"]
```

## Stack

- **Backend:** Python 3.11+, FastAPI, Uvicorn, LangGraph, SQLAlchemy 2.0, `psycopg`, `pgvector`, `pypdf`, `uv`
- **Database:** PostgreSQL 16 (`pgvector` HNSW + `tsvector` GIN), SQLite fallback for local development
- **Frontend:** Next.js 15, React 19, TypeScript, Tailwind CSS v4, Radix UI, Framer Motion
- **Testing & Evals:** `pytest`, `ruff`, ESLint

## Quick Start

### Docker Compose

```bash
cp .env.example .env
docker compose up --build
```

- Frontend: http://localhost:3000
- Backend API: http://localhost:8000/docs
- Health / Readiness: `GET /health`, `GET /ready`

### Local Development

```bash
cp .env.example .env
cp frontend/.env.example frontend/.env.local
```

Backend:

```bash
cd backend
uv sync --extra dev
uv run uvicorn app.main:app --reload --port 8000
```

Frontend:

```bash
cd frontend
npm install
npm run dev
```

Leave `OPENAI_API_KEY` and `TAVILY_API_KEY` blank in `.env` to run in deterministic local mode, or add keys for live OpenAI and Tavily calls.

## Tests & Evaluation

```bash
cd backend
uv run pytest tests -v
uv run pytest -c pyproject.toml ../evals/test_evals.py -v
uv run ruff check app tests ../evals
```

Frontend checks:

```bash
cd frontend
npm run lint
npm run build
```

## Structure

```text
neptune/
├── backend/              # FastAPI server, LangGraph pipeline, pgvector retrieval, tests
├── frontend/             # Next.js UI, trace viewer, citation panel, benchmarks view
├── corpus/               # Default markdown documents seeded at startup
├── evals/                # Golden dataset, eval runner, and JSON results
├── .github/              # CI workflow and templates
├── .env.example
├── docker-compose.yml
├── CONTRIBUTING.md
├── CODE_OF_CONDUCT.md
└── LICENSE
```

## Contributing

See [CONTRIBUTING.md](CONTRIBUTING.md) and [CODE_OF_CONDUCT.md](CODE_OF_CONDUCT.md). Licensed under [MIT](LICENSE).
