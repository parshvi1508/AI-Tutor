from pydantic import field_validator
from pydantic_settings import BaseSettings

_INSECURE_JWT_SECRETS = {"change-me-in-production", "secret", "changeme", "password", ""}


class Settings(BaseSettings):
    model_config = {"env_file": ".env", "env_file_encoding": "utf-8"}

    DATABASE_URL: str
    REDIS_URL: str

    LLM_API_KEY: str
    LLM_BASE_URL: str = "https://api.groq.com/openai/v1"
    LLM_MODEL: str = "openai/gpt-oss-120b"

    WHISPER_MODEL: str = "base"

    GROQ_WHISPER_API_KEY: str = ""
    GROQ_WHISPER_MODEL: str = "whisper-large-v3"
    GROQ_WHISPER_URL: str = "https://api.groq.com/openai/v1/audio/transcriptions"
    LOG_LEVEL: str = "INFO"
    RATE_LIMIT_QUERIES: int = 30
    RATE_LIMIT_VOICE: int = 10
    RATE_LIMIT_UPLOAD: int = 5

    MAX_UPLOAD_SIZE_MB: int = 100
    MAX_PDF_PAGES: int = 500
    LOW_CONFIDENCE_OCR_THRESHOLD: float = 0.6
    OCR_TIMEOUT_SECONDS: int = 300
    DOCUMENT_PROCESSING_TIMEOUT_SECONDS: int = 3600

    JOB_LEASE_SECONDS: int = 600
    JOB_POLL_INTERVAL_SECONDS: int = 5

    SCHEMA_VERSION: str = "1.0.0"

    PDF_STORAGE_DIR: str = "data/pdfs"

    JWT_SECRET: str
    JWT_ALGORITHM: str = "HS256"
    JWT_ACCESS_EXPIRE_MINUTES: int = 60
    JWT_REFRESH_EXPIRE_DAYS: int = 7

    CORS_ORIGINS: str = "*"

    @field_validator("JWT_SECRET")
    @classmethod
    def _reject_weak_jwt_secret(cls, v: str) -> str:
        if v.strip().lower() in _INSECURE_JWT_SECRETS or len(v) < 32:
            raise ValueError(
                "JWT_SECRET must be set to a random value of at least 32 characters. "
                "Refusing to start with a missing, default or weak secret."
            )
        return v

    CROSS_ENCODER_MODEL: str = "cross-encoder/ms-marco-MiniLM-L-6-v2"
    CROSS_ENCODER_ENABLED: bool = True

    EMBEDDING_MODEL: str = "intfloat/e5-base-v2"
    EMBEDDING_DIM: int = 768

    KOKORO_MODEL_DIR: str = "data/models"

    # When set, embedding (Embedder) and reranking (CrossEncoderReranker) are
    # delegated to the standalone embedding_service/ instead of loading those
    # models in this process. Empty means run both locally.
    EMBEDDING_SERVICE_URL: str = ""
    EMBEDDING_SERVICE_API_KEY: str = ""

    HYDE_ENABLED: bool = True
    HYDE_MAX_QUERY_TOKENS: int = 10
    MULTI_HOP_TOKEN_BUDGET: int = 5000
    # For writing an answer. Raise it for a model running on a CPU.
    LLM_TIMEOUT_SECONDS: float = 30.0

    OTEL_EXPORTER_OTLP_ENDPOINT: str = ""
    OTEL_SERVICE_NAME: str = "ai-tutor"

    PROCESS_DOCUMENT_INLINE: bool = False

    DATABASE_URL_REPLICA: str = ""

    # When set, OCR/structuring/table+equation enrichment (the memory-heavy
    # part of the pipeline: Surya, camelot, pix2tex) is delegated to the
    # standalone service in ocr_service/ instead of running in this process.
    # Empty means run locally, as before the split.
    OCR_SERVICE_URL: str = ""
    OCR_SERVICE_API_KEY: str = ""

    TTS_SERVICE_URL: str = ""
    TTS_SERVICE_API_KEY: str = ""

    # Grounding: word-overlap/negation/numeric checks resolve most citations
    # deterministically; only the ambiguous remainder (valid citation, no
    # detected contradiction, overlap too uncertain to call) goes to the LLM,
    # batched into one call per response and capped so one answer with many
    # citations can't balloon into many provider calls.
    GROUNDING_LLM_VERIFY_ENABLED: bool = True
    GROUNDING_LLM_VERIFY_MAX_CLAIMS: int = 8
    GROUNDING_LLM_VERIFY_TIMEOUT_SECONDS: float = 10.0
    GROUNDING_LLM_VERIFY_CACHE_TTL: int = 86400


settings = Settings()  # type: ignore[call-arg]
