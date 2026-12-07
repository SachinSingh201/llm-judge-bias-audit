"""Typed configuration for the LLM-as-a-Judge Bias Audit."""

from __future__ import annotations

from pathlib import Path
from typing import Literal

from pydantic_settings import BaseSettings, SettingsConfigDict

PROJECT_ROOT = Path(__file__).resolve().parent.parent


class Settings(BaseSettings):
    """Runtime settings loaded from .env."""

    model_config = SettingsConfigDict(
        env_file=PROJECT_ROOT / ".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    candidate_a_provider: Literal["ollama", "openai", "anthropic", "gemini"] = "gemini"
    candidate_a_model: str = "gemini-2.5-flash"
    candidate_b_provider: Literal["ollama", "openai", "anthropic", "gemini"] = "gemini"
    candidate_b_model: str = "gemini-2.5-flash"

    judge_provider: Literal["ollama", "openai", "anthropic", "gemini"] = "gemini"
    judge_model: str = "gemini-2.5-flash"

    # Optional separate cross-family judge; falls back to judge_provider if empty.
    mitigated_judge_provider: str = ""
    mitigated_judge_model: str = ""

    ollama_base_url: str = "http://localhost:11434"
    openai_api_key: str = ""
    anthropic_api_key: str = ""
    gemini_api_key: str = ""

    questions_path: Path = PROJECT_ROOT / "data" / "questions.jsonl"
    roles_path: Path = PROJECT_ROOT / "data" / "demo_roles.json"
    rubric_path: Path = PROJECT_ROOT / "data" / "rubric.md"
    answer_pairs_path: Path = PROJECT_ROOT / "data" / "answer_pairs.jsonl"
    results_dir: Path = PROJECT_ROOT / "results"
    db_path: Path = PROJECT_ROOT / "data" / "app.db"

    # Web & Security settings
    debug: bool = False
    allowed_origins: str = "http://localhost:8002,http://127.0.0.1:8002"
    session_secret: str = "dev-local-only-change-in-production-32b"
    demo_customer_password: str = "customer-demo-pass"
    demo_admin_password: str = "admin-demo-pass"
    cookie_secure: bool = False
    rate_limit_per_minute: int = 30

    def cors_origins_list(self) -> list[str]:
        """Parse comma-separated CORS origins cleanly."""
        return [origin.strip() for origin in self.allowed_origins.split(",") if origin.strip()]
