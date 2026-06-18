from typing import Optional
from functools import lru_cache
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    APP_NAME: str = "LLM Orchestrator"
    APP_ENV: str = "development"
    DEBUG: bool = True

    DATABASE_URL: str = "sqlite:///./orchestrator.db"
    REDIS_URL: Optional[str] = None

    DEFAULT_LLM_PROVIDER: str = "stub"
    VECTOR_STORE_TYPE: str = "stub"

    HOST: str = "0.0.0.0"
    PORT: int = 8000

    API_SECRET_KEY: str = "dev-secret-key-change-in-production"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 1440

    LOG_LEVEL: str = "INFO"
    TRACE_ENABLED: bool = True

    MAX_WORKFLOW_NODES: int = 100
    MAX_EXECUTION_TIME: int = 300
    DEFAULT_TOKEN_LIMIT: int = 100000


@lru_cache()
def get_settings() -> Settings:
    return Settings()
