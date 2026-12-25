"""Базовая конфигурация приложения."""

import pathlib

from dotenv import load_dotenv
from pydantic_settings import BaseSettings, SettingsConfigDict

load_dotenv()


class Settings(BaseSettings):
    """Конфигурация приложения."""

    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8")

    # === Application ===
    APP_NAME: str = "My FastAPI Application"
    APP_VERSION: str = "1.0.0"
    APP_DESCRIPTION: str = "A FastAPI application with JWT authentication and PostgreSQL database."
    DOCS_URL: str = "/docs"
    REDOC_URL: str = "/redoc"
    OPENAPI_URL: str = "/openapi.json"
    API_PREFIX: str = "/api"
    RAG_DATA_PATH: pathlib.Path = pathlib.Path("knowledge_base")
    GEMINI_API_KEY: str = ""

    # === Logging ===
    LOG_DIR: str = "logs"
    LOG_MAX_BYTES: int = 10 * 1024 * 1024
    LOG_BACKUP_COUNT: int = 5

    # === Database ===
    # Только PostgreSQL (pgvector). Переопределяется переменной окружения DATABASE_URL.
    DATABASE_URL: str = "postgresql+asyncpg://postgres:password@postgres:5432/mydatabase"

    # === JWT ===
    JWT_SECRET_KEY: str = "change-me-to-a-long-random-secret-key-with-at-least-32-bytes"
    JWT_ALGORITHM: str = "HS256"
    JWT_ACCESS_TOKEN_EXPIRE_MINUTES: int = 30
    JWT_REFRESH_TOKEN_EXPIRE_DAYS: int = 7

    # === REFRESH ===
    REFRESH_TOKEN_BYTES: int = 64
    REFRESH_TOKEN_PREFIX: str = "refresh:"
    REFRESH_FAMILY_PREFIX: str = "refresh_family:"
    USER_FAMILIES_PREFIX: str = "user_families:"

    # === RAG ===
    RAG_BATCH_SIZE: int = 50
    RAG_EMBEDDING_MODEL: str = "gemini-embedding-2"
    RAG_EMBEDDING_DIM: int = 768
    RAG_ENTITIES_PATH: pathlib.Path = pathlib.Path("knowledge_base/entities")

    RAG_CANDIDATES_MULTIPLIER: int = 4
    RAG_MIN_CANDIDATES: int = 20
    RAG_MAX_CANDIDATES: int = 60

    # Зафиксированная версия: default@latest и fast@latest сильно проседают на структурированных чанках
    RAG_RERANK_MODEL: str = "semantic-ranker-default-004"
    RAG_RERANK_LOCATION: str = "global"
    RAG_RERANK_TIMEOUT: float = 5.0
    RAG_RERANK_RETRY_ATTEMPTS: int = 2
    RAG_RERANK_MIN_SCORE: float = 0.25
    RAG_RERANK_BLOCK_EXPAND_THRESHOLD: float = 0.65

    # === AI ===
    LLM_BASE_URL: str = "http://localhost:11434/v1"
    LLM_API_KEY: str = "ollama"
    LLM_MODEL: str = "llama3.1"
    LLM_TIMEOUT: int = 20
    LLM_TEMPERATURE: float = 0.0
    LLM_AI_CONFIDENCE_THRESHOLD: float = 0.8
    LLM_ESCALATION_CONFIDENCE_THRESHOLD: float = 0.65
    LLM_TOKEN_LIMIT: int = 1024
    LLM_RETRY_ATTEMPTS: int = 5
    LLM_RETRY_WAIT_MULTIPLIER: float = 1.5
    LLM_RETRY_WAIT_MAX: int = 4
    LLM_TASK_MAX_RETRIES: int = 3
    LLM_TASK_RETRY_WAIT_MULTIPLIER: int = 30
    LLM_TASK_RETRY_WAIT_MAX: int = 300

    # === Redis ===
    REDIS_URL: str = "redis://redis:6379/0"
    CONVERSATION_CACHE_TTL_SECONDS: int = 60
    CONVERSATION_CACHE_KEY_PREFIX: str = "conversations:item:"

    # === Celery ===
    CELERY_BROKER_URL: str = "redis://redis:6379/0"
    CELERY_RESULT_BACKEND: str = "redis://redis:6379/0"

    # === OpenTelemetry ===
    OTEL_SERVICE_NAME: str = "ai-support-web"
    OTEL_EXPORTER_OTLP_ENDPOINT: str = "http://jaeger:4317"
    OTEL_EXPORTER_OTLP_INSECURE: bool = True
    OTEL_ENVIRONMENT: str = "development"

    # === Business limits ===
    MAX_OPERATOR_ACTIVE_CONVERSATIONS: int = 5


settings = Settings()
