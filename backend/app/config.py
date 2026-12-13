from urllib.parse import urlparse

from pydantic import Field, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")
    app_env: str = "development"
    database_url: str = "sqlite:///./jebitrade.sqlite3"
    frontend_origins: str = "http://localhost:3000"
    enable_demo: bool = True
    demo_secret: str = ""
    supabase_url: str = ""
    supabase_publishable_key: str = ""
    admin_user_ids: str = ""
    finnhub_api_key: str = ""
    finnhub_live_entitlement: bool = False
    alpha_vantage_api_key: str = ""
    coingecko_demo_api_key: str = ""
    redis_url: str = ""
    background_monitor: bool = False
    monitor_seconds: int = Field(default=60, ge=10, le=3600)
    smtp_host: str = ""
    smtp_port: int = Field(default=465, ge=1, le=65535)
    smtp_user: str = ""
    smtp_password: str = ""
    smtp_from: str = ""

    @field_validator("database_url")
    @classmethod
    def driver(cls, value):
        for prefix in ("postgres://", "postgresql://"):
            if value.startswith(prefix):
                return "postgresql+psycopg://" + value[len(prefix):]
        if value.startswith(("sqlite://", "postgresql+psycopg://")):
            return value
        raise ValueError("Use a PostgreSQL or SQLite database URL")

    @property
    def origins(self):
        return [item.strip().rstrip("/") for item in self.frontend_origins.split(",") if item.strip()]

    @property
    def admins(self):
        return {item.strip().lower() for item in self.admin_user_ids.split(",") if item.strip()}

    @model_validator(mode="after")
    def validate_configuration(self):
        if self.app_env not in {"development", "test", "production"}:
            raise ValueError("Invalid APP_ENV")
        if bool(self.supabase_url) != bool(self.supabase_publishable_key):
            raise ValueError("Configure both Supabase URL and publishable key")
        if self.supabase_url and urlparse(self.supabase_url).scheme != "https":
            raise ValueError("SUPABASE_URL must use HTTPS")
        if self.app_env == "production":
            if self.database_url.startswith("sqlite:"):
                raise ValueError("Production requires PostgreSQL")
            if not self.origins or any(urlparse(origin).scheme != "https" or "*" in origin for origin in self.origins):
                raise ValueError("Production requires explicit HTTPS frontend origins")
            if self.enable_demo and len(self.demo_secret) < 32:
                raise ValueError("Production demo mode requires a 32-character or longer DEMO_SECRET")
        if bool(self.smtp_host) != bool(self.smtp_from) or bool(self.smtp_user) != bool(self.smtp_password):
            raise ValueError("Configure the SMTP host, sender and optional credential pair")
        return self


settings = Settings()
