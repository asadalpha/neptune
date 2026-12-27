from __future__ import annotations

import json
import re
from dataclasses import dataclass
from typing import Any, Literal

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


FOLLOWUP_PRONOUNS = frozenset(
    {"it", "its", "they", "them", "their", "this", "that", "those", "these", "there"}
)


def _chat_completion(
    system_prompt: str,
    user_prompt: str,
    history: list[dict[str, str]] | None = None,
    temperature: float = 0.0,
) -> str | None:
    settings = get_settings()
    messages: list[dict[str, str]] = [{"role": "system", "content": system_prompt}]
    if history:
        for msg in history[-6:]:
            role = msg.get("role")
            content = msg.get("content", "")
            if role in {"user", "assistant"} and content:
                messages.append({"role": role, "content": content[:1200]})
    messages.append({"role": "user", "content": user_prompt})

    if settings.use_openai and settings.openai_api_key:
        try:
            with httpx.Client(timeout=25.0) as client:
                resp = client.post(
                    "https://api.openai.com/v1/chat/completions",
                    headers={"Authorization": f"Bearer {settings.openai_api_key}"},
                    json={
                        "model": settings.openai_chat_model,
                        "temperature": temperature,
                        "messages": messages,
                    },
                )
                resp.raise_for_status()
                return resp.json()["choices"][0]["message"]["content"].strip()
        except Exception:
            return None

    if settings.use_ollama and settings.ollama_base_url:
        try:
            base = settings.ollama_base_url.rstrip("/")
            with httpx.Client(timeout=35.0) as client:
                resp = client.post(
                    f"{base}/api/chat",
                    json={
                        "model": settings.ollama_chat_model,
                        "stream": False,
                        "options": {"temperature": temperature},
                        "messages": messages,
                    },
                )
                resp.raise_for_status()
                return resp.json()["message"]["content"].strip()
        except Exception:
            return None

    return None


def contextualize_query(query: str, chat_history: list[dict[str, str]] | None = None) -> str:
    """Resolves follow-up pronouns and shorthand using prior turns."""
    if not chat_history:
        return query

    prior_users = [
        m["content"] for m in chat_history if m.get("role") == "user" and m.get("content")
    ]
    if not prior_users:
        return query

    words = re.findall(r"[a-z0-9_]+", query.lower())
    needs_context = len(words) <= 7 or any(w in FOLLOWUP_PRONOUNS for w in words)
    if not needs_context:
        return query

    llm_out = _chat_completion(
        "Rewrite the user's follow-up question into a standalone search query using the "
        "conversation history. Return ONLY the standalone query.",
        f"Latest follow-up: {query}",
        history=chat_history[-4:],
    )
    if llm_out:
        return llm_out.strip().strip('"')

    # Deterministic carry-over: append core topic tokens from the previous user turn
    last_topic_tokens = tokenize(prior_users[-1])[:6]
    current_set = set(tokenize(query))
    carry = [t for t in last_topic_tokens if t not in current_set]
    if not carry:
        return query
    return f"{query} {' '.join(carry[:4])}"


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

    llm_out = _chat_completion(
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


HARD_CONSTRAINT_EXCLUSIONS = frozenset({"neptune"})
YEAR_RE = re.compile(r"\b(?:19|20)\d{2}\b")
PROPER_NOUN_RE = re.compile(r"(?<!^)\b[A-Z][a-z]{2,}\b")


def _extract_hard_constraints(query: str) -> set[str]:
    """Extracts specific years and proper-noun entities (excluding app name) from query."""
    constraints: set[str] = set(YEAR_RE.findall(query))
    # Skip first token in query to avoid normal sentence-start capitalization
    words = query.split()
    tail = " ".join(words[1:]) if len(words) > 1 else ""
    for match in PROPER_NOUN_RE.findall(tail):
        lower = match.lower()
        if lower not in HARD_CONSTRAINT_EXCLUSIONS:
            constraints.add(lower)
    return constraints


def grade_chunks(query: str, chunks: list[RetrievedChunk]) -> tuple[list[RetrievedChunk], int]:
    """Returns (passed_chunks, total_evaluated) using semantic, lexical, and entity checks."""
    if not chunks:
        return [], 0

    query_tokens = set(tokenize(query))
    min_overlap = 2 if len(query_tokens) >= 4 else 1
    hard_constraints = _extract_hard_constraints(query)
    passed: list[RetrievedChunk] = []

    for chunk in chunks:
        full_lower = f"{chunk.title} {chunk.section} {chunk.content}".lower()
        if hard_constraints and not all(c in full_lower for c in hard_constraints):
            continue

        chunk_tokens = set(tokenize(full_lower))
        overlap = len(query_tokens & chunk_tokens)
        if chunk.rerank_score >= 0.27 and overlap >= min_overlap:
            passed.append(chunk)

    return passed, len(chunks)


def rewrite_query(original_query: str, attempt: int) -> str:
    llm_out = _chat_completion(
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
    chat_history: list[dict[str, str]] | None = None,
) -> str:
    if not evidence:
        return REFUSAL_MESSAGE

    context_block = "\n\n".join(
        f"[{item['index']}] ({item['title']} — {item['section']}): {item['content']}"
        for item in evidence
    )

    if explain_mode:
        llm_out = _chat_completion(
            "You are Neptune, a technical research assistant. Provide a clear, structured "
            "explanation of the document using ONLY the numbered evidence sections below. "
            "Include a short Overview followed by Key Sections/Takeaways, citing inline with "
            "[1], [2], etc.",
            f"Request: {query}\n\nDocument Sections:\n{context_block}",
            history=chat_history,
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

    llm_out = _chat_completion(
        "You are Neptune, a grounded technical research assistant. Answer the user's question "
        "strictly using ONLY the provided numbered evidence blocks. Cite every factual claim "
        "inline using [1], [2], etc. If the evidence does not answer the question, respond ONLY "
        f'with: "{REFUSAL_MESSAGE}"',
        f"Question: {query}\n\nEvidence:\n{context_block}",
        history=chat_history,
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

    llm_out = _chat_completion(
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


METRIC_UNIT_RE = re.compile(
    r"(\b\d+(?:\.\d+)?)\s*(seconds?|secs?|s\b|minutes?|mins?|ms|hours?|hrs?|%|percent)",
    re.IGNORECASE,
)


def _normalize_unit(unit: str) -> str:
    u = unit.lower()
    if u in {"s", "sec", "secs", "second", "seconds"}:
        return "s"
    if u in {"min", "mins", "minute", "minutes"}:
        return "min"
    if u in {"hr", "hrs", "hour", "hours"}:
        return "hr"
    if u in {"%", "percent"}:
        return "%"
    return u


def detect_conflicts(
    query: str,
    evidence: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    """Detects numeric/policy contradictions across distinct source documents."""
    if len(evidence) < 2:
        return []

    llm_out = _chat_completion(
        "Compare the numbered evidence blocks for factual contradictions relevant to the query. "
        'Return JSON: {"conflicts": [{"topic": str, "claim_a": str, "source_a": int, '
        '"claim_b": str, "source_b": int}]}. If none, return {"conflicts": []}.',
        json.dumps({"query": query, "evidence": evidence[:5]}),
    )
    if llm_out:
        try:
            parsed = json.loads(llm_out)
            items = parsed.get("conflicts", [])
            if isinstance(items, list):
                return items[:3]
        except Exception:
            pass

    # Deterministic sentence-level conflict detection across distinct documents
    query_tokens = set(tokenize(query))
    topic_anchors = (
        "ttl",
        "timeout",
        "failover",
        "sla",
        "limit",
        "retry",
        "threshold",
        "rotation",
        "interval",
    )
    observations: list[tuple[str, int, str, str, str]] = []
    for item in evidence[:5]:
        idx = int(item["index"])
        doc_id = str(item.get("document_id") or item.get("title") or idx)
        title = str(item.get("title") or "Document")
        content = str(item.get("content") or "")
        for sent in re.split(r"\n+|(?<=[.!?])\s+", content):
            clean = sent.strip().lstrip("-* ").strip()
            if len(clean) < 12:
                continue
            sent_tokens = set(tokenize(clean))
            shared_topics = [
                t
                for t in topic_anchors
                if t in sent_tokens
                and (
                    not query_tokens
                    or t in query_tokens
                    or len(sent_tokens & query_tokens) >= 1
                )
            ]
            if not shared_topics:
                continue
            for val, raw_unit in METRIC_UNIT_RE.findall(clean):
                norm_u = _normalize_unit(raw_unit)
                observations.append(
                    (shared_topics[0], idx, doc_id, title, f"{val} {norm_u}|{clean}")
                )

    conflicts: list[dict[str, Any]] = []
    seen_pairs: set[tuple[str, str, str]] = set()
    for i, (topic_a, idx_a, doc_a, title_a, payload_a) in enumerate(observations):
        val_a, sent_a = payload_a.split("|", 1)
        num_a, unit_a = val_a.split(" ", 1)
        for topic_b, idx_b, doc_b, title_b, payload_b in observations[i + 1 :]:
            if doc_a == doc_b or topic_a != topic_b:
                continue
            val_b, sent_b = payload_b.split("|", 1)
            num_b, unit_b = val_b.split(" ", 1)
            if unit_a == unit_b and num_a != num_b:
                pair_key = tuple(sorted([f"{doc_a}:{val_a}", f"{doc_b}:{val_b}"])) + (topic_a,)
                if pair_key in seen_pairs:
                    continue
                seen_pairs.add(pair_key)  # type: ignore[arg-type]
                conflicts.append(
                    {
                        "topic": topic_a.upper(),
                        "source_a": idx_a,
                        "title_a": title_a,
                        "claim_a": f"{val_a} ({sent_a[:160]})",
                        "source_b": idx_b,
                        "title_b": title_b,
                        "claim_b": f"{val_b} ({sent_b[:160]})",
                    }
                )
    return conflicts[:3]
