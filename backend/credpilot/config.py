"""Settings. Every value is overridable through CREDPILOT_* variables or .env."""
import os
import secrets
from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict

ROOT = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="CREDPILOT_", env_file=ROOT / ".env", extra="ignore")

    env: Literal["development", "production"] = "development"
    # Empty means: start the embedded PostgreSQL under var/pgdata (development only).
    database_url: str = ""
    var_dir: Path = ROOT / "var"
    jwt_secret: str = ""
    jwt_ttl_minutes: int = 480
    cors_origins: str = "http://localhost:5173,http://127.0.0.1:5173"

    llm_provider: Literal["mock", "gemini", "anthropic", "openai"] = "mock"
    gemini_model: str = "gemini-3.5-flash-lite"
    # Read under its conventional name, without the CREDPILOT_ prefix.
    gemini_api_key: SecretStr = Field(default=SecretStr(""), validation_alias="GEMINI_API_KEY")
    llm_timeout_s: float = 45.0  # per attempt
    llm_max_attempts: int = Field(default=3, ge=1, le=5)
    anthropic_model: str = "claude-opus-5-5"
    openai_model: str = ""
    # "hash" is a deterministic offline embedding; "fastembed" runs a local model.
    embedding_provider: Literal["hash", "fastembed"] = "hash"
    reranker: Literal["lexical", "fastembed"] = "lexical"

    sql_timeout_ms: int = 5000
    sql_max_rows: int = 200
    sql_max_retries: int = 2
    retrieval_top_k: int = 6
    max_upload_mb: int = 15
    ocr_enabled: bool = True
    rate_limit_per_minute: int = 120
    login_rate_limit_per_minute: int = 10
    log_format: Literal["text", "json"] = "text"
    sec_user_agent: str = "credpilot-research-client"

    @property
    def llm_model(self) -> str:
        return {"mock": "none", "gemini": self.gemini_model, "anthropic": self.anthropic_model,
                "openai": self.openai_model}[self.llm_provider]

    @property
    def secret(self) -> str:
        if self.jwt_secret:
            return self.jwt_secret
        if self.env == "production":
            raise RuntimeError("CREDPILOT_JWT_SECRET must be set in production")
        path = self.var_dir / "secret.key"
        if not path.exists():
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(secrets.token_hex(32))
        return path.read_text().strip()

    def validate_runtime(self) -> None:
        if self.env == "production":
            if "*" in self.cors_origins:
                raise RuntimeError("CREDPILOT_CORS_ORIGINS must list explicit origins in production")
            if not self.database_url:
                raise RuntimeError("CREDPILOT_DATABASE_URL is required in production")
            if len(self.secret) < 32:
                raise RuntimeError("CREDPILOT_JWT_SECRET must be at least 32 characters")
        if self.llm_provider == "gemini" and not self.gemini_api_key.get_secret_value().strip():
            raise RuntimeError("GEMINI_API_KEY is required for the gemini provider")
        if self.llm_provider == "openai" and not self.openai_model:
            raise RuntimeError("CREDPILOT_OPENAI_MODEL is required for the openai provider")
        if self.llm_provider == "openai" and not os.getenv("OPENAI_API_KEY"):
            raise RuntimeError("OPENAI_API_KEY is required for the openai provider")


@lru_cache
def get_settings() -> Settings:
    return Settings()
