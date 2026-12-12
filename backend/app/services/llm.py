from __future__ import annotations

import json
import re
from dataclasses import dataclass
from typing import Literal

import httpx

from app.core.config import get_settings
from app.services.embeddings import tokenize
from app.services.retrieval import RetrievedChunk

REFUSAL_MESSAGE = "I couldn't find verified evidence in the docs to answer this."

RouteDecision = Literal["internal_rag", "explain_doc", "web_search", "direct_chat"]

GREETING_PATTERNS = frozenset(
    {"hi", "hello", "hey", "greetings", "thanks", "thank you", "who are you"}
)

SYNONYM_EXPANSIONS: dict[str, str] = {
    "hallucination": "groundedness guard unsupported claims refusal",
    "hallucinations": "groundedness guard unsupported claims refusal",
    "latency": "ttft time to first token p95 ef_search",
    "slow": "latency ttft p95 ef_search pooling",
    "retry": "rewrite retry_count max retries loop cap",
    "retries": "rewrite retry_count max retries loop cap",
    "fallback": "web_fallback_enabled tavily refusal",
    "fusion": "reciprocal rank fusion rrf k=60",
    "search": "hybrid retrieval pgvector tsvector bm25",
    "eval": "evaluation golden dataset faithfulness recall",
    "evals": "evaluation golden dataset faithfulness recall",
    "rate": "rate limiter sliding window 429",
    "limit": "rate limiter sliding window 429",
    "cicd": "github actions pytest faithfulness gate",
    "ci": "github actions pytest faithfulness gate",
}


@dataclass(slots=True)
class WebResult:
    title: str
    url: str
    content: str
    score: float


def _openai_chat(system_prompt: str, user_prompt: str, temperature: float = 0.0) -> str | None:
    settings = get_settings()
    if not (settings.use_openai and settings.openai_api_key):
        return None
    try:
        with httpx.Client(timeout=25.0) as client:
            resp = client.post(
                "https://api.openai.com/v1/chat/completions",
                headers={"Authorization": f"Bearer {settings.openai_api_key}"},
                json={
                    "model": settings.openai_chat_model,
                    "temperature": temperature,
                    "messages": [
                        {"role": "system", "content": system_prompt},
                        {"role": "user", "content": user_prompt},
                    ],
                },
            )
            resp.raise_for_status()
            return resp.json()["choices"][0]["message"]["content"].strip()
    except Exception:
        return None


def classify_route(
    query: str,
    web_fallback_enabled: bool,
    document_id: str | None = None,
) -> RouteDecision:
    cleaned = re.sub(r"[^\w\s]", "", query.lower()).strip()
    is_short_greeting = len(cleaned.split()) <= 2 and cleaned in {"hi", "hello", "hey"}
    if cleaned in GREETING_PATTERNS or is_short_greeting:
        return "direct_chat"

    lower = query.lower()
    if document_id and any(
        kw in lower
        for kw in ("explain", "summarize", "summary", "overview", "walkthrough", "break down")
    ):
        return "explain_doc"

    llm_out = _openai_chat(
        "Classify the query into one label: internal_rag, explain_doc, web_search, or direct_chat. "
        "Return ONLY the label.",
        f"Query: {query}\nWeb fallback enabled: {web_fallback_enabled}",
    )
    if llm_out in {"internal_rag", "explain_doc", "web_search", "direct_chat"}:
        if llm_out == "web_search" and not web_fallback_enabled:
            return "internal_rag"
        return llm_out  # type: ignore[return-value]

    if web_fallback_enabled and any(
        kw in lower for kw in ("latest news", "today's weather", "current stock price", "who won")
    ):
        return "web_search"
    return "internal_rag"


def grade_chunks(query: str, chunks: list[RetrievedChunk]) -> tuple[list[RetrievedChunk], int]:
    """Returns (passed_chunks, total_evaluated). Uses semantic + lexical entailment threshold."""
    if not chunks:
        return [], 0

    query_tokens = set(tokenize(query))
    min_overlap = 2 if len(query_tokens) >= 4 else 1
    passed: list[RetrievedChunk] = []

    for chunk in chunks:
        chunk_tokens = set(tokenize(f"{chunk.title} {chunk.section} {chunk.content}"))
        overlap = len(query_tokens & chunk_tokens)
        # Require both reranker relevance and genuine domain keyword overlap
        if chunk.rerank_score >= 0.27 and overlap >= min_overlap:
            passed.append(chunk)

    return passed, len(chunks)


def rewrite_query(original_query: str, attempt: int) -> str:
    llm_out = _openai_chat(
        "Rewrite the search query to improve technical document retrieval. "
        "Expand acronyms and add precise technical terms. Return only the rewritten query.",
        f"Original query: {original_query}\nAttempt: {attempt}",
    )
    if llm_out:
        return llm_out.strip().strip('"')

    tokens = tokenize(original_query)
    expansions: list[str] = []
    for tok in tokens:
        if tok in SYNONYM_EXPANSIONS and SYNONYM_EXPANSIONS[tok] not in expansions:
            expansions.append(SYNONYM_EXPANSIONS[tok])

    if expansions:
        return f"{original_query} {' '.join(expansions[:2])}"
    if attempt == 1:
        return f"{original_query} architecture specification parameters"
    return f"{original_query} implementation threshold metrics"


def search_web_tavily(query: str) -> list[WebResult]:
    settings = get_settings()
    if not settings.tavily_api_key:
        return []
    try:
        with httpx.Client(timeout=15.0) as client:
            resp = client.post(
                "https://api.tavily.com/search",
                json={
                    "api_key": settings.tavily_api_key,
                    "query": query,
                    "max_results": 3,
                    "include_answer": False,
                },
            )
            resp.raise_for_status()
            results = resp.json().get("results", [])
            return [
                WebResult(
                    title=str(r.get("title") or "Web Source"),
                    url=str(r.get("url") or ""),
                    content=str(r.get("content") or "")[:900],
                    score=float(r.get("score") or 0.75),
                )
                for r in results
                if r.get("content")
            ]
    except Exception:
        return []


def synthesize_answer(
    query: str,
    evidence: list[dict[str, str | float | int]],
    explain_mode: bool = False,
) -> str:
    if not evidence:
        return REFUSAL_MESSAGE

    context_block = "\n\n".join(
        f"[{item['index']}] ({item['title']} — {item['section']}): {item['content']}"
        for item in evidence
    )

    if explain_mode:
        llm_out = _openai_chat(
            "You are Neptune, a technical research assistant. Provide a clear, structured "
            "explanation of the document using ONLY the numbered evidence sections below. "
            "Include a short Overview followed by Key Sections/Takeaways, citing inline with "
            "[1], [2], etc.",
            f"Request: {query}\n\nDocument Sections:\n{context_block}",
        )
        if llm_out:
            return llm_out

        doc_title = str(evidence[0].get("title") or "Document")
        sections_out: list[str] = [f"### Overview of {doc_title}"]
        for item in evidence[:5]:
            idx = int(item["index"])
            section = str(item.get("section") or "Section")
            content = str(item["content"]).strip()
            sentences = [
                s.strip().lstrip("-* ").strip()
                for s in re.split(r"\n+|(?<=[.!?])\s+(?=[A-Z`\"])", content)
                if len(s.strip()) > 12 and not s.strip().startswith("```")
            ]
            summary_line = sentences[0].rstrip(".") if sentences else content[:180].strip()
            sections_out.append(f"- **{section}:** {summary_line}. [{idx}]")
        return "\n".join(sections_out)

    llm_out = _openai_chat(
        "You are Neptune, a grounded technical research assistant. Answer the user's question "
        "strictly using ONLY the provided numbered evidence blocks. Cite every factual claim "
        "inline using [1], [2], etc. If the evidence does not answer the question, respond ONLY "
        f'with: "{REFUSAL_MESSAGE}"',
        f"Question: {query}\n\nEvidence:\n{context_block}",
    )
    if llm_out:
        return llm_out

    # Deterministic grounded synthesizer: extract the highest-scoring sentences from top evidence
    query_tokens = set(tokenize(query))
    selected_bullets: list[str] = []
    used_sentences: set[str] = set()

    for item in evidence[:4]:
        idx = int(item["index"])
        content = str(item["content"])
        section_tokens = set(tokenize(str(item.get("section", ""))))
        lines = [
            s.strip().lstrip("-* ").strip()
            for s in re.split(r"\n+|(?<=[.!?])\s+(?=[A-Z`\"])", content)
            if len(s.strip()) > 16 and not s.strip().startswith("```")
        ]
        scored_sents = []
        for sent in lines:
            s_toks = set(tokenize(sent))
            overlap = len(query_tokens & s_toks)
            sec_overlap = len(query_tokens & section_tokens)
            scored_sents.append((overlap, sec_overlap, len(sent), sent))
        scored_sents.sort(key=lambda x: (x[0], x[1], -abs(x[2] - 140)), reverse=True)

        max_from_chunk = 3 if len(selected_bullets) == 0 else 2
        added_from_chunk = 0
        for overlap, sec_overlap, _, sent in scored_sents:
            if overlap <= 0 and sec_overlap == 0 and added_from_chunk > 0:
                break
            if overlap == 0 and sec_overlap == 0 and len(scored_sents) > 2:
                continue
            clean_sent = sent.rstrip(".")
            if clean_sent not in used_sentences:
                used_sentences.add(clean_sent)
                selected_bullets.append(f"{clean_sent}. [{idx}]")
                added_from_chunk += 1
            if added_from_chunk >= max_from_chunk:
                break

    if not selected_bullets:
        return REFUSAL_MESSAGE

    lead = selected_bullets[0]
    if len(selected_bullets) == 1:
        return lead
    rest = "\n".join(f"- {b}" for b in selected_bullets[1:])
    return f"{lead}\n\n{rest}"


def verify_groundedness(answer: str, evidence: list[dict[str, str | float | int]]) -> bool:
    if not answer or answer.strip() == REFUSAL_MESSAGE:
        return False
    if not evidence:
        return False

    # Check inline citation presence
    cited_indices = {int(m) for m in re.findall(r"\[(\d+)\]", answer)}
    valid_indices = {int(item["index"]) for item in evidence}
    if not (cited_indices & valid_indices):
        return False

    llm_out = _openai_chat(
        "Verify whether all factual claims in the answer are supported by the evidence. "
        'Reply with JSON: {"grounded": true | false}.',
        json.dumps({"answer": answer, "evidence": evidence[:5]}),
    )
    if llm_out:
        try:
            parsed = json.loads(llm_out)
            return bool(parsed.get("grounded", True))
        except Exception:
            pass

    # Deterministic entailment check: answer tokens should substantially overlap cited evidence
    ans_tokens = set(tokenize(re.sub(r"\[\d+\]", "", answer)))
    ev_tokens: set[str] = set()
    for item in evidence:
        if int(item["index"]) in cited_indices:
            ev_tokens.update(tokenize(str(item["content"])))
    if not ans_tokens:
        return False
    overlap_ratio = len(ans_tokens & ev_tokens) / len(ans_tokens)
    return overlap_ratio >= 0.45
