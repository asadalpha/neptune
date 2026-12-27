# Neptune

Self-correcting RAG engine and evaluation harness built with FastAPI, LangGraph, PostgreSQL (`pgvector`), and Next.js.

## Overview

Neptune combines dense vector similarity (`pgvector`) and sparse full-text search (`tsvector` / BM25) using Reciprocal Rank Fusion (`k = 60`), reranks candidates, grades retrieval relevance inside a LangGraph state machine, and checks across documents for contradictory claims before streaming cited answers. When retrieved evidence is weak, it resolves multi-turn context, rewrites the query (capped at 2 retries), optionally falls back to web search via Tavily, or refuses to answer if supporting evidence is missing.

## Request Flow

```mermaid
flowchart TD
    U["User Query or Upload"] -->|"POST /api/documents"| ING["Ingestion (PDF / MD / TXT)"]
    ING -->|"Chunk + Embed"| DB[("PostgreSQL pgvector + FTS / SQLite")]
    ING -->|"Dedicated Document Thread"| CHAT["POST /api/chat/stream (SSE)"]
    U -->|"Query + History + Scope"| CHAT

    CHAT --> R["Router & Coreference Resolver"]
    R -->|"direct_chat"| GEN["Generator"]
    R -->|"web_search"| WEB["Web Search (Tavily)"]
    R -->|"internal_rag / explain_doc"| RET["Hybrid Retrieve + Rerank"]

    RET --> GR["Relevance Grader"]
    GR -->|"Passed >= threshold"| CC["Cross-Doc Conflict Check"]
    GR -->|"Low relevance & retry < 2"| RW["Query Rewriter"]
    RW --> RET
    GR -->|"Retries exhausted & 0 passed"| FB{"Web Fallback?"}
    FB -->|"Yes"| WEB
    FB -->|"No"| GD["Groundedness Guard"]

    CC --> GEN
    WEB --> GEN
    GEN --> GD
    GD -->|"Grounded"| OUT["SSE citations + conflicts + tokens + done"]
    GD -->|"Unsupported"| REF["Refusal"]
```

## Capabilities

- **Multi-Turn Follow-Ups:** Resolves conversational follow-up queries against recent thread history before retrieval.
- **Cross-Document Conflict Detection:** Flags numeric/policy contradictions across distinct documents (such as legacy vs. current incident runbooks) inside the execution trace and citation inspector.
- **Closed-Loop Eval Capture:** Save any response directly into `evals/golden_dataset.json` via `POST /api/evals/capture` or the UI `Save Eval` button.
- **Upload-to-Explain Threads:** Uploading a file automatically opens a document-scoped thread and streams a structured cited summary.
- **Flexible Model Providers:** Runs zero-key locally, or switches via `.env` to OpenAI, local Ollama (`OLLAMA_BASE_URL`), or `fastembed` ONNX embeddings.

## Stack

- **Backend:** Python 3.11+, FastAPI, Uvicorn, LangGraph, SQLAlchemy 2.0, `psycopg`, `pgvector`, `pypdf`, `uv`
- **Database:** PostgreSQL 16 (`pgvector` HNSW + `tsvector` GIN), SQLite fallback for local development
- **Frontend:** Next.js 15, React 19, TypeScript, Tailwind CSS v4, Radix UI, Framer Motion
- **Testing & Evals:** `pytest`, `ruff`, ESLint (50-case golden suite with `p50 / p95 / p99` latency & faithfulness gates)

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

Leave `OPENAI_API_KEY`, `OLLAMA_BASE_URL`, and `TAVILY_API_KEY` blank in `.env` to run in deterministic local mode, or configure keys for OpenAI, Ollama, and Tavily.

## Deployment

- **Database:** Provision PostgreSQL with `pgvector` (e.g., Neon) and set `DATABASE_URL`.
- **Backend:** Deploy using `railway.toml`, `render.yaml`, or `backend/Dockerfile` (`GET /ready` health check).
- **Frontend:** Deploy `frontend/` to Vercel (`frontend/vercel.json`) with `NEXT_PUBLIC_API_URL` set to your backend URL and `NEPTUNE_CORS_ORIGINS` updated on the backend.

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
├── frontend/             # Next.js UI, trace viewer, conflict/citation panel, benchmarks view
├── corpus/               # Default technical markdown documents seeded at startup
├── evals/                # 50-case golden dataset, eval runner, and JSON results
├── .github/              # CI workflow and templates
├── .env.example
├── docker-compose.yml
├── railway.toml
├── render.yaml
├── CONTRIBUTING.md
├── CODE_OF_CONDUCT.md
└── LICENSE
```

## Contributing

See [CONTRIBUTING.md](CONTRIBUTING.md) and [CODE_OF_CONDUCT.md](CODE_OF_CONDUCT.md). Licensed under [MIT](LICENSE).
