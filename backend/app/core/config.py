"""Settings read from environment variables."""

from functools import lru_cache

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    database_url: str
    redis_url: str
    jwt_secret: str = Field(min_length=32)

    access_token_minutes: int = 15
    refresh_token_days: int = 7
    invitation_hours: int = 72
    password_reset_minutes: int = 60

    # detection defaults, used until the office changes them
    time_window_minutes: int = 15
    block_threshold: int = 3
    colony_block_ratio: float = 0.5
    duplicate_window_minutes: int = 30

    # links in emails open these pages; the token is added as ?token=...
    invitation_link: str = "http://localhost:3000/invite"
    password_reset_link: str = "http://localhost:3000/reset-password"
    cors_origins: list[str] = ["http://localhost:3000"]

    smtp_host: str = "localhost"
    smtp_port: int = 1025
    smtp_username: str = ""
    smtp_password: str = ""
    smtp_starttls: bool = False
    email_from: str = "OutageNet <no-reply@example.com>"


@lru_cache
def get_settings() -> Settings:
    return Settings()
