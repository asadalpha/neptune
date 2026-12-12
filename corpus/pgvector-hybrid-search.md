# PostgreSQL & pgvector Hybrid Retrieval Architecture

## Overview
Neptune combines dense vector similarity search via `pgvector` with PostgreSQL full-text search (`tsvector` + `GIN` index) to achieve high recall on both conceptual questions and exact symbol/error-code lookups.

## Indexing Strategy
### Dense Embeddings and HNSW
Vector columns use 1536-dimensional embeddings stored with `vector(1536)`. For low-latency approximate nearest neighbor (ANN) queries, Neptune configures an HNSW index using `vector_cosine_ops` with `m = 16` and `ef_construction = 64`. During query execution, `hnsw.ef_search` defaults to `40` to balance recall and p95 latency under 25ms on 100k chunks.

### Sparse Lexical Search (BM25 / tsvector)
Every chunk stores a generated `tsvector` column (`to_tsvector('english', content)`) indexed with `GIN`. Queries are parsed via `websearch_to_tsquery('english', query)` and ranked with `ts_rank_cd` so exact identifiers such as `RRF_K`, `ef_search`, or `HTTP_429` are never lost in embedding compression.

## Reciprocal Rank Fusion (RRF)
Candidate lists from dense search (top 20) and sparse search (top 20) are merged using Reciprocal Rank Fusion with smoothing constant `k = 60`:

```
RRF_score(doc) = 1 / (60 + rank_dense(doc)) + 1 / (60 + rank_sparse(doc))
```

Using `k = 60` dampens outlier ranks from either retriever and promotes chunks corroborated by both semantic similarity and lexical overlap.

## Cross-Encoder Reranking
The fused top-20 candidates are scored jointly against the query using a cross-encoder reranker. Unlike bi-encoders that compress query and document independently, cross-encoders perform full token-level cross-attention, pruning false positives down to the final top-5 high-precision evidence chunks.
