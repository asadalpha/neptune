# Neptune Self-Correcting LangGraph State Machine

## Graph Topology & Bounded Cycles
Neptune models retrieval-augmented generation as an explicit state machine rather than a linear chain. Every node updates a typed `AgentState` containing `query`, `rewritten_query`, `route`, `candidates`, `graded_chunks`, `retry_count`, `web_fallback_enabled`, `citations`, `answer`, and `grounded`.

### 1. Query Router Node
The Router inspects the incoming question and selects one of three routes:
- `internal_rag`: Technical, architecture, or uploaded-document questions requiring grounded evidence.
- `web_search`: Explicit requests for current external news or out-of-corpus facts when web fallback is enabled.
- `direct_chat`: Simple conversational greetings or meta-questions about the assistant itself.

### 2. Retrieve & Rerank Node
Executes hybrid retrieval (pgvector cosine + BM25/tsvector RRF) over the selected document scope (`all` or `uploads`), returning the top-20 fused candidates and reranking down to the top-5 chunks.

### 3. Relevance Grader & Query Rewriter Loop
Each of the top-5 chunks is graded for semantic relevance against the user intent. If the passed chunk ratio falls below the relevance threshold (default `0.4`, i.e., fewer than 2 of 5 chunks pass), the graph routes to the **Query Rewriter**.
- **Retry Cap:** `retry_count` is strictly capped at `2` iterations. This guarantees bounded execution time, predictable p95 latency, and zero runaway token loops.
- **Query Expansion:** The rewriter reformulates acronyms, decomposes multi-hop sub-questions, and injects domain synonyms before re-entering the Retrieve node.

### 4. Web Fallback vs. Honest Refusal
If `retry_count` reaches `2` and relevant internal evidence is still insufficient:
- When `web_fallback_enabled` is `true`, the graph transitions to the **Web Fallback Node** (Tavily search) to gather external citations.
- When `web_fallback_enabled` is `false` (or web search yields no credible evidence), the **Groundedness Guard** emits an explicit, honest refusal: `"I couldn't find verified evidence in the docs to answer this."`

### 5. Groundedness Guard
Before finalizing any response, the Groundedness Guard verifies that every factual claim in the draft answer is entailed by at least one cited chunk (`[1]`, `[2]`, ...). Unsupported claims are stripped or trigger a refusal rather than hallucinating.
