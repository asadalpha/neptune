# Contributing to Neptune

Thanks for your interest in contributing to **Neptune**! Whether you are improving retrieval accuracy, adding evaluation cases, or refining the UI, we welcome clean, well-tested pull requests.

## Quick Local Setup (No API Keys Needed)

1. **Fork & Clone**
   ```bash
   git clone https://github.com/<your-handle>/neptune.git
   cd neptune
   cp .env.example .env
   ```

2. **Backend (`uv` + Python 3.11+)**
   ```bash
   cd backend
   uv sync --extra dev
   uv run uvicorn app.main:app --reload --port 8000
   ```

3. **Frontend (Node.js 20+)**
   ```bash
   cd frontend
   cp .env.example .env.local
   npm install
   npm run dev
   ```

4. **Docker Compose (Full Stack + PostgreSQL `pgvector`)**
   ```bash
   docker compose up --build
   ```

## Running Checks & the p99 Evaluation Harness

Before opening a pull request, verify all backend tests, lints, evaluation gates, and frontend builds:

```bash
# Backend unit tests + p99 / faithfulness evaluation suite
cd backend
uv run pytest tests ../evals/test_evals.py -v
uv run ruff check app tests ../evals

# Frontend lint + production build
cd ../frontend
npm run lint
npm run build
```

### Evaluation Quality Gates
- **Faithfulness:** Must remain `>= 85%` (`FAITHFULNESS_THRESHOLD = 0.85`).
- **Recall@5:** Must remain `>= 85%`.
- **Refusal Accuracy:** Must remain `>= 90%`.
- **Tail Latency (p99):** Must remain `<= 1800 ms` (`P99_LATENCY_BUDGET_MS = 1800.0`).

## Where to Contribute
- **Retrieval & Reranking:** `backend/app/services/retrieval.py` & `backend/app/services/embeddings.py`
- **LangGraph Nodes & Guardrails:** `backend/app/graph/engine.py` & `backend/app/services/llm.py`
- **Golden Dataset & Metrics:** `evals/golden_dataset.json` & `evals/run_evals.py`
- **Frontend UI & Accessibility:** `frontend/src/components/`

## Pull Request Guidelines
- Keep changes focused and modular; avoid exposing raw ML hyperparameters in the main chat UI.
- Add or update tests in `backend/tests/` or `evals/golden_dataset.json` for behavior changes.
- Commit updated `evals/results/latest.json` only if your PR intentionally changes evaluation baselines.
