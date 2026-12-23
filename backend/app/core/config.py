"""Application settings, loaded from environment variables and an optional .env file.

All configuration flows through the single `Settings` object below, so the rest
of the code never reads `os.environ` directly.
"""

from functools import lru_cache
from typing import Annotated, Literal

from pydantic import Field, field_validator, model_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict

INSECURE_DEV_SECRET = "dev-only-insecure-secret-change-me"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str = "PasteRoom API"
    app_version: str = "0.1.0"
    environment: Literal["development", "staging", "production"] = "development"
    debug: bool = False
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR"] = "INFO"

    # Async driver (asyncpg). Format: postgresql+asyncpg://user:password@host:port/dbname
    database_url: str = "postgresql+asyncpg://localshare:localshare@localhost:5432/localshare"
    # Connection pool: at most pool_size + max_overflow open connections per process.
    db_pool_size: int = 10
    db_max_overflow: int = 10
    # Fail fast instead of hanging requests when Postgres is unreachable or stuck.
    db_connect_timeout_seconds: float = 10
    db_command_timeout_seconds: float = 30

    # For signing server-issued values. Room tokens no longer use it (they are random
    # and checked against room_members), but it stays required so anything signed later is safe.
    secret_key: str = INSECURE_DEV_SECRET

    # NoDecode lets us accept a plain comma-separated string instead of JSON.
    cors_origins: Annotated[list[str], NoDecode] = ["http://localhost:3000"]

    # Uploaded files are stored on disk under this directory (git-ignored).
    storage_dir: str = "./media"
    max_upload_bytes: int = 100 * 1024 * 1024  # 100 MB per file
    # Per-room caps, so one room can't fill the disk or grow without bound.
    max_room_items: int = 500
    max_room_bytes: int = 1024 * 1024 * 1024  # 1 GB of files per room
    # Uploads are refused while the disk has less free space than this.
    min_free_disk_bytes: int = 1024 * 1024 * 1024  # 1 GB

    # How often expired rooms, items and files are deleted. 0 disables the job.
    cleanup_interval_seconds: int = 60
    # Rows deleted per transaction, and the most time one run may take. A larger
    # backlog drains over several runs, so cleanup never holds up requests.
    cleanup_batch_size: int = Field(default=500, ge=1, le=5000)
    cleanup_max_run_seconds: float = Field(default=20, gt=0)
    # How often to look for files and folders left behind by crashes (a full disk scan).
    cleanup_orphan_interval_seconds: int = Field(default=1800, ge=60)

    # Abuse limits, per client IP address. Turn off only for local development:
    # repeated testing from one machine hits them quickly.
    # Redis: shared rate limits and live-update fan-out across processes and servers.
    # Required outside development; in development, leave unset to use in-memory versions.
    redis_url: str | None = None
    redis_max_connections: int = 50

    # Real-time streams (Server-Sent Events), per API process.
    realtime_max_streams: int = 10_000
    # A whole classroom often shares one public IP, so this is generous.
    realtime_max_streams_per_client: int = 200
    realtime_max_streams_per_member: int = 10  # tabs of one browser in one room
    # Streams end after this long and the client reconnects at once: spreads
    # long-lived connections across servers after scaling or a deploy.
    realtime_stream_max_seconds: int = 900
    realtime_heartbeat_seconds: int = 15  # keep well under 35 s: the browser treats that much silence as dead
    rate_limit_stream_per_minute: int = 60

    rate_limit_enabled: bool = True
    rate_limit_create_room_per_hour: int = 30
    rate_limit_join_per_5_minutes: int = 30
    rate_limit_items_per_minute: int = 120
    # Looking up a room by code; stops scripts from enumerating short codes.
    rate_limit_lookup_per_minute: int = 60

    @field_validator("cors_origins", mode="before")
    @classmethod
    def split_cors_origins(cls, value: object) -> object:
        if isinstance(value, str):
            return [origin.strip() for origin in value.split(",") if origin.strip()]
        return value

    @model_validator(mode="after")
    def require_real_secret_outside_development(self) -> "Settings":
        if self.environment != "development" and (
            self.secret_key == INSECURE_DEV_SECRET or len(self.secret_key) < 32
        ):
            raise ValueError(
                "SECRET_KEY must be set to a random value of at least 32 characters "
                "outside development. Generate one with: "
                "python -c 'import secrets; print(secrets.token_urlsafe(48))'"
            )
        if self.environment != "development" and not self.rate_limit_enabled:
            raise ValueError("RATE_LIMIT_ENABLED=false is only allowed in development.")
        if self.environment != "development" and self.debug:
            raise ValueError("DEBUG=true is only allowed in development: it exposes tracebacks.")
        if self.environment != "development" and not self.redis_url:
            raise ValueError(
                "REDIS_URL is required outside development: rate limits and live updates must be "
                "shared by every API process (e.g. redis://localhost:6379/0)."
            )
        return self


@lru_cache
def get_settings() -> Settings:
    """Build settings once and reuse them for the life of the process."""
    return Settings()
