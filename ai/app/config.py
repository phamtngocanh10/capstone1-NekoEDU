# filepath: app/config.py
from functools import lru_cache
from pathlib import Path

from pydantic import Field, SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


PROJECT_ROOT = Path(__file__).resolve().parents[1]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=PROJECT_ROOT / ".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str = "NEKO Edu AI02"
    app_env: str = "development"
    host: str = "127.0.0.1"
    port: int = 8001
    log_level: str = "INFO"
    database_url: SecretStr | None = Field(default=None, repr=False)
    # One key, or several comma-separated keys to rotate without downtime.
    ai_api_key: SecretStr | None = Field(default=None, repr=False)
    # None -> Swagger/OpenAPI enabled everywhere except APP_ENV=production.
    enable_docs: bool | None = None
    # Comma-separated frontend origins allowed for CORS (empty = disabled, backend server-to-server only).
    cors_origins: str = ""
    rate_limit_per_minute: int = 600
    trust_proxy_headers: bool = True
    database_connect_timeout_seconds: int = 5
    model_path: Path = PROJECT_ROOT / "models" / "enrollment_forecast.pkl"
    model_metadata_path: Path = PROJECT_ROOT / "models" / "enrollment_metadata.json"
    model_training_report_path: Path = (
        PROJECT_ROOT / "models" / "forecast_training_report.json"
    )
    data_quality_report_path: Path = (
        PROJECT_ROOT / "models" / "data_quality_report.json"
    )
    baseline_report_path: Path = PROJECT_ROOT / "models" / "baseline_report.json"
    processed_data_dir: Path = PROJECT_ROOT / "data" / "processed"

    @field_validator(
        "model_path",
        "model_metadata_path",
        "model_training_report_path",
        "data_quality_report_path",
        "baseline_report_path",
        "processed_data_dir",
        mode="after",
    )
    @classmethod
    def resolve_relative_paths(cls, v: Path) -> Path:
        if not v.is_absolute():
            return PROJECT_ROOT / v
        return v

    @property
    def docs_enabled(self) -> bool:
        if self.enable_docs is not None:
            return self.enable_docs
        return self.app_env.lower() != "production"

    @property
    def is_production(self) -> bool:
        return self.app_env.lower() == "production"

    @property
    def cors_origins_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip() and o.strip() != "*"]


@lru_cache
def get_settings() -> Settings:
    return Settings()
