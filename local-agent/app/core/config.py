from functools import lru_cache
from pathlib import Path

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

_ROOT_ENV = Path(__file__).resolve().parents[3] / ".env"


class LocalAgentSettings(BaseSettings):
    """Runtime settings for the Windows local diagnostic agent."""

    model_config = SettingsConfigDict(
        env_prefix="LOCAL_AGENT_",
        env_file=(str(_ROOT_ENV), ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    host: str = Field(default="127.0.0.1")
    port: int = Field(default=8787, ge=1024, le=65535)
    allowed_origins: str = Field(
        default="http://localhost:5173,http://127.0.0.1:5173,https://wifi-doctor-ai.vercel.app"
    )
    command_timeout_seconds: float = Field(default=5.0, ge=1.0, le=15.0)
    probe_timeout_seconds: float = Field(default=2.5, ge=0.5, le=10.0)
    ping_count: int = Field(default=5, ge=1, le=10)
    iperf3_host: str | None = Field(default=None)
    tshark_path: str | None = Field(default=None)
    packet_capture_dir: str | None = Field(default=None)
    packet_max_duration_seconds: int = Field(default=60, ge=5, le=120)
    packet_max_packets: int = Field(default=10_000, ge=100, le=50_000)
    packet_max_file_mb: int = Field(default=25, ge=1, le=100)
    packet_max_upload_mb: int = Field(default=25, ge=1, le=100)

    @property
    def allowed_origins_list(self) -> list[str]:
        return [origin.strip() for origin in self.allowed_origins.split(",") if origin.strip()]


@lru_cache(maxsize=1)
def get_settings() -> LocalAgentSettings:
    """Return cached settings instance."""
    return LocalAgentSettings()
