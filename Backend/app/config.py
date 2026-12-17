import os
from pathlib import Path
from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_ENV_FILE = str(Path(__file__).resolve().parent.parent / ".env")


class Settings(BaseSettings):
    PROJECT_NAME: str = "UrbanPulse AI Platform"
    API_V1_STR: str = "/api"
    ENVIRONMENT: str = "development"

    # PostgreSQL + PostGIS Connection
    DATABASE_URL: str = "postgresql://urbanpulse:urbanpulse_secret@localhost:5432/urbanpulse_db"

    # JWT Authentication & Authorization
    JWT_SECRET: str = "urbanpulse_super_secret_jwt_key_change_in_production_9876543210_token"
    JWT_ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 1440  # 24 hours

    # Uploads Storage
    UPLOAD_DIR: str = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "uploads"))
    MAX_UPLOAD_SIZE_MB: int = 30

    # Downstream AI Engine Toggle (for fault tolerance validation)
    AI_SERVICE_ENABLED: bool = False

    # Track A (Category Classifier) & Track F (RAG Action Brief) LLM Configuration
    LLM_BASE_URL: str = "http://localhost:11434/v1"
    LLM_API_KEY: str = "ollama"
    LLM_MODEL: str = "urbanpulse-classifier"
    LLM_USE_FEW_SHOT: bool = False
    LLM_TIMEOUT_SECONDS: float = 20.0
    RAG_LLM_MODEL: str = "llama3.2:3b"

    # Multimodal 10s Video Analysis (Google Gemini SDK)
    GEMINI_API_KEY: str = ""
    GEMINI_MODEL: str = "gemini-3.5-flash-lite"

    model_config = SettingsConfigDict(
        env_file=(BACKEND_ENV_FILE, ".env"),
        env_file_encoding="utf-8",
        extra="ignore"
    )


settings = Settings()

# Ensure upload directory exists
os.makedirs(settings.UPLOAD_DIR, exist_ok=True)
