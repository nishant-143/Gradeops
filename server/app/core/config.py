"""
Application configuration settings.

Loads from environment variables using Pydantic settings.
All required settings are validated at module load time.
"""

import logging
import secrets
from pydantic_settings import BaseSettings
from typing import List

logger = logging.getLogger(__name__)


class Settings(BaseSettings):
    """
    Application settings loaded from environment variables.

    Uses Pydantic v2 BaseSettings for validation and type conversion.
    """

    # Application
    APP_NAME: str = "GradeOps"
    DEBUG: bool = False
    HOST: str = "0.0.0.0"
    PORT: int = 8000

    # CORS
    ALLOWED_ORIGINS: List[str] = [
        "http://localhost:3000",
        "http://localhost:5173",
        "http://127.0.0.1:3000",
        "http://127.0.0.1:5173",
    ]

    # Database (Supabase PostgreSQL)
    DATABASE_URL: str = ""
    DB_ECHO: bool = False
    DB_POOL_SIZE: int = 10
    DB_MAX_OVERFLOW: int = 20

    # Supabase Configuration
    SUPABASE_URL: str = ""
    SUPABASE_KEY: str = ""
    SUPABASE_ANON_KEY: str = ""
    SUPABASE_JWT_SECRET: str = ""

    # Supabase Storage Buckets
    SUPABASE_STORAGE_EXAM_PDFS_BUCKET: str = "exam-pdfs"
    SUPABASE_STORAGE_ANSWER_IMAGES_BUCKET: str = "answer-images"

    # LLM provider routing. LLM_PROVIDER is tried first, then LLM_FALLBACK_ORDER.
    # A provider without an API key is skipped. LLM_MODEL overrides the model of
    # LLM_PROVIDER only.
    LLM_PROVIDER: str = "groq"
    LLM_FALLBACK_ORDER: str = "groq,anthropic"
    LLM_MODEL: str = ""
    LLM_TEMPERATURE: float = 0.0
    LLM_MAX_RETRIES: int = 5
    LLM_REQUEST_TIMEOUT_SECONDS: int = 90
    # Ask the LLM to rewrite the per-criterion reasons as one paragraph. Off by
    # default: it doubles the calls, and the free Groq plan is limited per day.
    LLM_WRITE_SUMMARY: bool = False

    # Groq (primary LLM, has a free plan)
    GROQ_API_KEY: str = ""
    GROQ_MODEL: str = "openai/gpt-oss-120b"

    # Anthropic / Claude (optional fallback, paid)
    ANTHROPIC_API_KEY: str = ""
    ANTHROPIC_MODEL: str = "claude-sonnet-5-6"

    # Embeddings (for plagiarism detection)
    EMBEDDING_MODEL: str = "all-MiniLM-L6-v2"
    EMBEDDING_DIMENSION: int = 384

    # Plagiarism Detection
    PLAGIARISM_THRESHOLD: float = 0.85
    PLAGIARISM_TOP_K: int = 5
    # Short answers ("True", "42") are alike by nature, so they are not compared.
    PLAGIARISM_MIN_WORDS: int = 8

    # JWT Authentication
    SECRET_KEY: str = ""
    ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 30

    # File Upload
    MAX_UPLOAD_SIZE_MB: int = 50
    ALLOWED_FILE_TYPES: str = "pdf"

    # Pipeline
    # How many times a job interrupted by a server restart is started again
    PIPELINE_RETRY_COUNT: int = 2
    MAX_PDF_PAGES: int = 40

    # OCR service
    OCR_API_URL: str = "http://localhost:8001"
    OCR_TIMEOUT_SECONDS: int = 120
    OCR_MAX_RETRIES: int = 3
    # Answers read with less confidence than this go to a TA instead of the AI
    OCR_MIN_CONFIDENCE: float = 0.7

    # Logging
    LOG_LEVEL: str = "INFO"
    LOG_FORMAT: str = "json"

    class Config:
        """Pydantic config."""
        env_file = ".env"
        env_file_encoding = "utf-8"
        case_sensitive = True
        # The .env file is shared with the OCR service and may hold other keys
        extra = "ignore"


def get_settings() -> Settings:
    return Settings()


# Load settings at module import time
settings = get_settings()

# Anyone could forge a login with a key that is published in the repository, so
# a missing or sample key is replaced by a random one for this run.
SAMPLE_SECRET_KEYS = {
    "",
    "your-secret-key-change-in-production",
    "change-this-in-production",
}
if settings.SECRET_KEY in SAMPLE_SECRET_KEYS:
    settings.SECRET_KEY = secrets.token_urlsafe(48)
    logger.warning(
        "[WARNING] SECRET_KEY is not set. Using a temporary one: everyone is "
        "logged out whenever the server restarts. Set SECRET_KEY in server/.env."
    )

# Validate required settings
required_settings = {
    "DATABASE_URL": settings.DATABASE_URL,
    "SUPABASE_URL": settings.SUPABASE_URL,
    "SUPABASE_KEY": settings.SUPABASE_KEY,
}

missing_settings = [k for k, v in required_settings.items() if not v]
if missing_settings:
    logger.warning(
        f"[WARNING] Missing required environment variables: {', '.join(missing_settings)}"
    )

logger.info(f"[SUCCESS] Configuration loaded: {settings.APP_NAME} (Debug: {settings.DEBUG})")
