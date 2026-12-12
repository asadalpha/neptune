# RAG Evaluation & CI/CD Quality Gates

## Why Eval-Driven Development Matters
Retrieval-augmented systems regress silently when chunk sizes, prompt templates, or reranker thresholds change. Neptune treats evaluation as a first-class CI gate via a curated golden dataset (`evals/golden_dataset.json`) and automated `pytest` runner.

## Core Evaluation Metrics
1. **Retrieval Recall@5:** Measures whether at least one gold reference document/section appears in the top-5 reranked chunks. Target: +20–30% lift over naive single-pass dense retrieval.
2. **Faithfulness / Groundedness:** Checks whether claims in the generated answer are strictly supported by retrieved evidence and properly cited. Target: `>= 85%` in CI; builds fail below threshold.
3. **Unanswerable Refusal Accuracy:** Measures how reliably the assistant declines out-of-scope queries without fabricating answers. Target: `>= 90%`.
4. **p95 Time-to-First-Token (TTFT):** Tracks streaming responsiveness from request receipt to first answer token. Target: `< 1.8s`.

## Naive RAG vs. Agentic RAG Comparison
Naive RAG executes a single dense lookup (`top_k=5`) and passes results straight to generation, resulting in ~62% grounded accuracy and frequent hallucinations on unanswerable prompts. Adding hybrid RRF search, cross-encoder reranking, bounded query rewriting, and a groundedness guard lifts grounded accuracy above 88% and refusal accuracy above 92%.
