from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

_ROOT_ENV = Path(__file__).resolve().parents[3] / ".env"


class CloudSettings(BaseSettings):
    """Environment configuration for the Render cloud FastAPI service."""

    model_config = SettingsConfigDict(
        env_file=(str(_ROOT_ENV), ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
        populate_by_name=True,
    )

    cloud_env: str = Field(default="development", validation_alias="CLOUD_ENV")
    allowed_origins: str = Field(
        default="http://localhost:5173,http://127.0.0.1:5173",
        validation_alias="CLOUD_ALLOWED_ORIGINS",
    )
    groq_api_key: str | None = Field(default=None, validation_alias="GROQ_API_KEY")
    groq_model: str = Field(
        default="llama-3.3-70b-versatile",
        validation_alias="GROQ_MODEL",
    )
    groq_base_url: str = Field(
        default="https://api.groq.com/openai/v1",
        validation_alias="GROQ_BASE_URL",
    )
    ai_timeout_seconds: float = Field(
        default=15.0, ge=2.0, le=30.0, validation_alias="AI_TIMEOUT_SECONDS"
    )
    rate_limit_general_per_min: int = Field(
        default=60, ge=5, le=100_000, validation_alias="CLOUD_RATE_LIMIT_GENERAL_PER_MIN"
    )
    rate_limit_ai_per_min: int = Field(
        default=15, ge=2, le=100_000, validation_alias="CLOUD_RATE_LIMIT_AI_PER_MIN"
    )
    max_payload_bytes: int = Field(default=131_072, ge=4096, le=1_048_576)

    @property
    def allowed_origins_list(self) -> list[str]:
        return [o.strip() for o in self.allowed_origins.split(",") if o.strip()]

    @property
    def has_valid_groq_key(self) -> bool:
        key = (self.groq_api_key or "").strip()
        return bool(key) and key != "your_groq_api_key_here"


@lru_cache(maxsize=1)
def get_cloud_settings() -> CloudSettings:
    """Return cached cloud settings."""
    return CloudSettings()
