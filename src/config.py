from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    model_config = {"env_file": ".env", "env_file_encoding": "utf-8"}

    DATABASE_URL: str
    REDIS_URL: str

    LLM_API_KEY: str
    LLM_BASE_URL: str = "https://api.groq.com/openai/v1"
    LLM_MODEL: str = "llama-3.3-70b-versatile"

    WHISPER_MODEL: str = "base"
    LOG_LEVEL: str = "INFO"
    RATE_LIMIT_QUERIES: int = 30
    RATE_LIMIT_VOICE: int = 10
    RATE_LIMIT_UPLOAD: int = 5

    MAX_UPLOAD_SIZE_MB: int = 100
    MAX_PDF_PAGES: int = 500
    OCR_TIMEOUT_SECONDS: int = 300
    DOCUMENT_PROCESSING_TIMEOUT_SECONDS: int = 3600

    SCHEMA_VERSION: str = "1.0.0"

    PDF_STORAGE_DIR: str = "data/pdfs"

    JWT_SECRET: str = "change-me-in-production"
    JWT_ALGORITHM: str = "HS256"
    JWT_ACCESS_EXPIRE_MINUTES: int = 60
    JWT_REFRESH_EXPIRE_DAYS: int = 7

    CORS_ORIGINS: str = "*"

    CROSS_ENCODER_MODEL: str = "cross-encoder/ms-marco-MiniLM-L-6-v2"
    CROSS_ENCODER_ENABLED: bool = True

    EMBEDDING_MODEL: str = "intfloat/e5-base-v2"
    EMBEDDING_DIM: int = 768

    HYDE_ENABLED: bool = True
    HYDE_MAX_QUERY_TOKENS: int = 10
    MULTI_HOP_TOKEN_BUDGET: int = 5000

    OTEL_EXPORTER_OTLP_ENDPOINT: str = ""
    OTEL_SERVICE_NAME: str = "ai-tutor"

    CELERY_EAGER: bool = False
    CELERY_TASK_MAX_RETRIES: int = 3

    DATABASE_URL_REPLICA: str = ""

    OCR_LANGUAGES: str = "en"


settings = Settings()  # type: ignore[call-arg]
