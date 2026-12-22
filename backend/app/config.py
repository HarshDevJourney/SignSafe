from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    database_url: str = "postgresql+psycopg://signsafe:signsafe@localhost:5432/signsafe"
    redis_url: str = "redis://localhost:6379/0"

    # Strategy switches: "redis" | "memory" and "smtp" | "console"
    otp_store: str = "redis"
    email_backend: str = "smtp"

    smtp_host: str = "localhost"
    smtp_port: int = 1025
    email_from: str = "no-reply@signsafe.local"

    frontend_url: str = "http://localhost:3000"
    cors_origins: str = "http://localhost:3000"

    key_path: str = "/data/keys/ed25519.pem"
    session_secret: str = "change-me-in-dev"

    max_upload_mb: int = 10

    # Storage: we keep a small snapshot, not the document. See README, "Storage".
    signed_copy_days: int = 7  # how long the signed file stays downloadable. 0 keeps nothing.
    merkle_min_pages: int = 20  # PDFs with at least this many pages use a Merkle tree
    snapshot_text: str = "plain"  # "plain" keeps the text (shows removed lines); "hashed" keeps keyed hashes only
    link_ttl_hours: int = 48
    otp_ttl_seconds: int = 300
    otp_max_attempts: int = 3
    otp_lock_seconds: int = 900
    otp_rate_limit: int = 5
    otp_rate_window: int = 600
    session_ttl_seconds: int = 900


@lru_cache
def get_settings() -> Settings:
    return Settings()
