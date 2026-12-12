from __future__ import annotations

import hashlib
import math
import re
from collections import Counter

import httpx

from app.core.config import get_settings

TOKEN_RE = re.compile(r"[a-z0-9_]+")
STOPWORDS = frozenset(
    {
        "a",
        "an",
        "and",
        "are",
        "as",
        "at",
        "be",
        "by",
        "for",
        "from",
        "how",
        "in",
        "is",
        "it",
        "of",
        "on",
        "or",
        "that",
        "the",
        "this",
        "to",
        "what",
        "when",
        "where",
        "which",
        "why",
        "with",
    }
)


def tokenize(text: str) -> list[str]:
    tokens: list[str] = []
    for raw in TOKEN_RE.findall(text.lower()):
        if raw in STOPWORDS or len(raw) <= 1:
            continue
        tokens.append(raw)
        if "_" in raw:
            for part in raw.split("_"):
                if part and part not in STOPWORDS and len(part) > 1:
                    tokens.append(part)
    return tokens


def _hash_feature(feature: str, dim: int) -> tuple[int, float]:
    digest = hashlib.blake2b(feature.encode("utf-8"), digest_size=8).digest()
    val = int.from_bytes(digest, "little")
    idx = val % dim
    sign = 1.0 if ((val >> 63) & 1) == 0 else -1.0
    return idx, sign


def local_embed_text(text: str, dim: int = 1536) -> list[float]:
    """Deterministic normalized 1536-d feature-hashed embedding for offline/local execution."""
    vec = [0.0] * dim
    tokens = tokenize(text)
    if not tokens:
        return vec

    counts = Counter(tokens)
    for token, freq in counts.items():
        weight = 1.0 + math.log(freq)
        idx, sign = _hash_feature(f"tok:{token}", dim)
        vec[idx] += sign * weight

        # Add character trigrams so morphological variants share vector geometry
        if len(token) >= 4:
            padded = f"^{token}$"
            for i in range(len(padded) - 2):
                tri = padded[i : i + 3]
                t_idx, t_sign = _hash_feature(f"tri:{tri}", dim)
                vec[t_idx] += t_sign * 0.35

    # Add bigrams for phrase affinity
    for a, b in zip(tokens, tokens[1:], strict=False):
        b_idx, b_sign = _hash_feature(f"bi:{a}_{b}", dim)
        vec[b_idx] += b_sign * 0.8

    norm = math.sqrt(sum(v * v for v in vec))
    if norm == 0.0:
        return vec
    return [round(v / norm, 6) for v in vec]


def embed_texts(texts: list[str]) -> list[list[float]]:
    settings = get_settings()
    if not texts:
        return []
    if settings.use_openai and settings.openai_api_key:
        try:
            with httpx.Client(timeout=20.0) as client:
                resp = client.post(
                    "https://api.openai.com/v1/embeddings",
                    headers={"Authorization": f"Bearer {settings.openai_api_key}"},
                    json={
                        "model": settings.openai_embedding_model,
                        "input": texts,
                    },
                )
                resp.raise_for_status()
                data = resp.json()["data"]
                data.sort(key=lambda item: item["index"])
                return [item["embedding"] for item in data]
        except Exception:
            # Degrade gracefully to deterministic local embeddings if remote fails
            pass

    return [local_embed_text(t, settings.embedding_dim) for t in texts]


def cosine_similarity(a: list[float], b: list[float]) -> float:
    if not a or not b or len(a) != len(b):
        return 0.0
    dot = sum(x * y for x, y in zip(a, b, strict=False))
    na = math.sqrt(sum(x * x for x in a))
    nb = math.sqrt(sum(y * y for y in b))
    if na == 0.0 or nb == 0.0:
        return 0.0
    return dot / (na * nb)
