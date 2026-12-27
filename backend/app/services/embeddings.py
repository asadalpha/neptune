from __future__ import annotations

import hashlib
import math
import re
from collections import Counter
from functools import lru_cache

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


def _light_stem(token: str) -> str:
    """Lightweight suffix normalization so inflectional variants align locally."""
    if len(token) <= 4:
        return token
    for suffix in ("ings", "ing", "edly", "ies", "ied", "ment", "tion", "ed", "es", "ly", "s"):
        if token.endswith(suffix) and len(token) - len(suffix) >= 3:
            if suffix in {"ies", "ied"}:
                return token[: -len(suffix)] + "y"
            return token[: -len(suffix)]
    return token


def tokenize(text: str) -> list[str]:
    tokens: list[str] = []
    for raw in TOKEN_RE.findall(text.lower()):
        if raw in STOPWORDS or len(raw) <= 1:
            continue
        tokens.append(_light_stem(raw))
        if "_" in raw:
            for part in raw.split("_"):
                if part and part not in STOPWORDS and len(part) > 1:
                    tokens.append(_light_stem(part))
    return tokens


def _hash_feature(feature: str, dim: int) -> tuple[int, float]:
    digest = hashlib.blake2b(feature.encode("utf-8"), digest_size=8).digest()
    val = int.from_bytes(digest, "little")
    idx = val % dim
    sign = 1.0 if ((val >> 63) & 1) == 0 else -1.0
    return idx, sign


def _pad_or_truncate(vec: list[float], target_dim: int) -> list[float]:
    if len(vec) == target_dim:
        return vec
    if len(vec) > target_dim:
        sliced = vec[:target_dim]
        norm = math.sqrt(sum(v * v for v in sliced)) or 1.0
        return [round(v / norm, 6) for v in sliced]
    return vec + [0.0] * (target_dim - len(vec))


@lru_cache(maxsize=1)
def _get_fastembed_model():
    try:
        from fastembed import TextEmbedding  # type: ignore[import-not-found]

        return TextEmbedding(model_name="BAAI/bge-small-en-v1.5")
    except Exception:
        return None


def local_embed_text(text: str, dim: int = 1536) -> list[float]:
    """Deterministic normalized feature-hashed embedding for offline/local execution."""
    vec = [0.0] * dim
    tokens = tokenize(text)
    if not tokens:
        return vec

    counts = Counter(tokens)
    for token, freq in counts.items():
        weight = 1.0 + math.log(freq)
        idx, sign = _hash_feature(f"tok:{token}", dim)
        vec[idx] += sign * weight

        if len(token) >= 4:
            padded = f"^{token}$"
            for i in range(len(padded) - 2):
                tri = padded[i : i + 3]
                t_idx, t_sign = _hash_feature(f"tri:{tri}", dim)
                vec[t_idx] += t_sign * 0.35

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

    provider = settings.neptune_embed_provider
    use_openai = provider == "openai" or (provider == "auto" and settings.use_openai)
    use_ollama = provider == "ollama" or (provider == "auto" and settings.use_ollama)
    use_fastembed = provider == "fastembed"

    if use_openai and settings.openai_api_key:
        try:
            with httpx.Client(timeout=20.0) as client:
                resp = client.post(
                    "https://api.openai.com/v1/embeddings",
                    headers={"Authorization": f"Bearer {settings.openai_api_key}"},
                    json={
                        "model": settings.openai_embedding_model,
                        "input": texts,
                        "dimensions": settings.embedding_dim,
                    },
                )
                resp.raise_for_status()
                data = resp.json()["data"]
                data.sort(key=lambda item: item["index"])
                return [
                    _pad_or_truncate(item["embedding"], settings.embedding_dim)
                    for item in data
                ]
        except Exception:
            pass

    if use_ollama and settings.ollama_base_url:
        try:
            base = settings.ollama_base_url.rstrip("/")
            with httpx.Client(timeout=25.0) as client:
                resp = client.post(
                    f"{base}/api/embed",
                    json={"model": settings.ollama_embedding_model, "input": texts},
                )
                resp.raise_for_status()
                raw_vecs = resp.json().get("embeddings", [])
                if len(raw_vecs) == len(texts):
                    return [_pad_or_truncate(v, settings.embedding_dim) for v in raw_vecs]
        except Exception:
            pass

    if use_fastembed:
        model = _get_fastembed_model()
        if model is not None:
            try:
                vecs = [v.tolist() for v in model.embed(texts)]
                return [_pad_or_truncate(v, settings.embedding_dim) for v in vecs]
            except Exception:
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
