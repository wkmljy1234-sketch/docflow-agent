from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


PROJECT_ROOT = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=PROJECT_ROOT / ".env",
        env_file_encoding="utf-8",
        extra="ignore",
        populate_by_name=True,
    )

    deepseek_api_key: str = Field(alias="DEEPSEEK_API_KEY")
    deepseek_base_url: str = Field(default="https://api.deepseek.com", alias="DEEPSEEK_BASE_URL")
    deepseek_chat_model: str = Field(default="deepseek-flash", alias="DEEPSEEK_CHAT_MODEL")
    llm_timeout_seconds: float = Field(default=45.0, alias="LLM_TIMEOUT_SECONDS")
    llm_max_retries: int = Field(default=2, alias="LLM_MAX_RETRIES")

    database_url: str = Field(
        default="postgresql://docflow:docflow@localhost:5433/docflow", alias="DATABASE_URL"
    )
    redis_url: str = Field(default="redis://localhost:6379/0", alias="REDIS_URL")
    embedding_model: str = Field(default="BAAI/bge-small-en-v1.5", alias="EMBEDDING_MODEL")
    hf_home: Path = Field(default=PROJECT_ROOT / ".cache" / "huggingface", alias="HF_HOME")
    data_dir: Path = Field(default=PROJECT_ROOT / "data", alias="DOCFLOW_DATA_DIR")
    artifacts_dir: Path = Field(default=PROJECT_ROOT / "artifacts", alias="DOCFLOW_ARTIFACTS_DIR")
    upload_dir: Path = Field(default=PROJECT_ROOT / "artifacts" / "uploads", alias="DOCFLOW_UPLOAD_DIR")
    max_upload_bytes: int = Field(default=5 * 1024 * 1024, alias="MAX_UPLOAD_BYTES")
    frontend_origins: str = Field(
        default="http://localhost:5173,http://127.0.0.1:5173", alias="FRONTEND_ORIGINS"
    )

    @property
    def cors_origins(self) -> list[str]:
        return [origin.strip() for origin in self.frontend_origins.split(",") if origin.strip()]


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()
