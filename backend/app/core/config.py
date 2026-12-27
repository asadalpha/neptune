from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

REPO_ROOT = Path(__file__).resolve().parents[3]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=str(REPO_ROOT / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str = "Neptune"
    app_version: str = "1.0.0"

    database_url: str = Field(
        default=f"sqlite:///{(REPO_ROOT / 'backend' / 'neptune_local.db').as_posix()}"
    )

    openai_api_key: str | None = None
    openai_chat_model: str = "gpt-4o-mini"
    openai_embedding_model: str = "text-embedding-3-small"
    embedding_dim: int = 1536

    ollama_base_url: str | None = None
    ollama_chat_model: str = "llama3.2"
    ollama_embedding_model: str = "nomic-embed-text"

    tavily_api_key: str | None = None

    neptune_engine_mode: Literal["auto", "local", "openai", "ollama"] = "auto"
    neptune_embed_provider: Literal["auto", "local", "openai", "ollama", "fastembed"] = "auto"
    neptune_rate_limit_per_min: int = 30
    neptune_cors_origins: str = "http://localhost:3000"

    neptune_corpus_dir: Path = REPO_ROOT / "corpus"
    neptune_eval_artifact_path: Path = REPO_ROOT / "evals" / "results" / "latest.json"
    neptune_golden_dataset_path: Path = REPO_ROOT / "evals" / "golden_dataset.json"

    max_rewrite_retries: int = 2
    relevance_pass_threshold: float = 0.40
    rrf_k: int = 60
    retrieval_candidate_k: int = 20
    rerank_top_k: int = 5

    @property
    def cors_origins_list(self) -> list[str]:
        return [o.strip() for o in self.neptune_cors_origins.split(",") if o.strip()]

    @property
    def use_openai(self) -> bool:
        if self.neptune_engine_mode == "local":
            return False
        if self.neptune_engine_mode == "openai":
            return bool(self.openai_api_key)
        return bool(self.openai_api_key)

    @property
    def use_ollama(self) -> bool:
        if self.neptune_engine_mode == "ollama":
            return bool(self.ollama_base_url)
        if self.neptune_engine_mode == "auto" and not self.openai_api_key:
            return bool(self.ollama_base_url)
        return False

    @property
    def is_postgres(self) -> bool:
        return self.database_url.startswith("postgresql")


@lru_cache
def get_settings() -> Settings:
    return Settings()
