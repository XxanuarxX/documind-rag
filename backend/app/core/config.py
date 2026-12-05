from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

# backend/ directory, regardless of the current working directory.
BACKEND_DIR = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=BACKEND_DIR / ".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    DATABASE_URL: str
    GEMINI_API_KEY: str | None = None
    # Comma-separated list of allowed origins.
    CORS_ORIGINS: str = "http://localhost:3000"
    EMBEDDING_DIM: int = 768
    EMBEDDING_MODEL: str = "gemini-embedding-001"
    GENERATION_MODEL: str = "gemini-3.8-flash"
    # Retrieved chunks below this cosine similarity are discarded (0 disables it).
    MIN_SIMILARITY: float = 0.0
    # Chunking, measured in characters.
    CHUNK_SIZE: int = 1000
    CHUNK_OVERLAP: int = 150
    MAX_UPLOAD_MB: int = 20

    @property
    def is_demo_mode(self) -> bool:
        """True when no Gemini API key is configured."""
        return not (self.GEMINI_API_KEY and self.GEMINI_API_KEY.strip())

    @property
    def ai_mode(self) -> str:
        return "demo" if self.is_demo_mode else "gemini"

    @property
    def cors_origins_list(self) -> list[str]:
        return [o.strip() for o in self.CORS_ORIGINS.split(",") if o.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
