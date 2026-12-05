"""Application configuration loaded from environment variables."""
from functools import lru_cache
from pathlib import Path
from typing import List

from pydantic_settings import BaseSettings, SettingsConfigDict

REPO_ROOT = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=str(REPO_ROOT / ".env"), extra="ignore")

    env: str = "development"
    database_url: str = f"sqlite:///{(REPO_ROOT / 'swasthsaathi.db').as_posix()}"
    secret_key: str = "dev-insecure-secret-key-change-in-production-32chars"
    field_encryption_key: str = ""
    access_token_minutes: int = 15
    refresh_token_days: int = 30
    cors_origins: str = "http://localhost:5173,http://127.0.0.1:5173,http://localhost:3000"

    tesseract_cmd: str = ""
    ocr_fallback: str = "none"
    gemini_api_key: str = ""
    upload_dir: str = str(REPO_ROOT / "uploads")
    upload_retention_days: int = 7

    ss_smtp_host: str = ""
    ss_smtp_port: int = 587
    ss_smtp_user: str = ""
    ss_smtp_pass: str = ""

    vapid_public_key: str = ""
    vapid_private_key: str = ""
    vapid_claims_sub: str = "mailto:admin@swasthsaathi.local"

    sentry_dsn: str = ""

    @property
    def cors_origin_list(self) -> List[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()
