from __future__ import annotations

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    duo_integration_key: str = Field(alias="DUO_INTEGRATION_KEY", min_length=1)
    duo_secret_key: str = Field(alias="DUO_SECRET_KEY", min_length=1)
    duo_api_hostname: str = Field(alias="DUO_API_HOSTNAME", min_length=1)

    kafka_bootstrap_servers: str = Field(
        default="localhost:9092",
        alias="KAFKA_BOOTSTRAP_SERVERS",
        min_length=1,
    )

    ingestion_interval_minutes: int = Field(
        default=10,
        alias="INGESTION_INTERVAL_MINUTES",
        ge=1,
    )
    lookback_hours: int = Field(default=24, alias="LOOKBACK_HOURS", ge=1)

    state_file_path: str = Field(default="/data/state.json", alias="STATE_FILE_PATH", min_length=1)

    log_level: str = Field(default="INFO", alias="LOG_LEVEL", min_length=1)

    api_port: int = Field(default=8080, alias="API_PORT", ge=1, le=65535)

    api_host: str = Field(default="127.0.0.1", alias="API_HOST", min_length=1)

    connector_api_key: str = Field(alias="CONNECTOR_API_KEY", min_length=1)

    max_auth_failures: int = Field(default=3, alias="MAX_AUTH_FAILURES", ge=1)


def load_settings() -> Settings:
    return Settings()


def mask_integration_key(integration_key: str) -> str:
    if not integration_key:
        return ""
    return integration_key[:4] + "***"
