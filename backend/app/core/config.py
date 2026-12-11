from functools import lru_cache
from pathlib import Path
from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_ROOT = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    APP_NAME: str = "FuelFlow — Mining Fuel Management & FIMCS System"
    APP_ENV: str = "development"
    API_V1_PREFIX: str = "/api/v1"

    DATABASE_URL: str = "postgresql+psycopg2://postgres:12345678@localhost:5432/fuel_management_app"

    JWT_SECRET_KEY: str = "change-this-to-a-long-random-secret-key-in-production"
    JWT_ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 30
    REFRESH_TOKEN_EXPIRE_DAYS: int = 7

    UPLOAD_DIR: str = "uploads"
    AI_MODELS_DIR: str = "ai_models"
    METER_AI_FALLBACK_URL: str = ""

    CORS_ORIGINS: list[str] = [
        "http://localhost:5170",
        "http://127.0.0.1:5170",
        "http://localhost:5180",
        "http://127.0.0.1:5180",
        "http://localhost:8000",
        "http://127.0.0.1:8000",
    ]

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    @property
    def upload_path(self) -> Path:
        p = Path(self.UPLOAD_DIR)
        return p if p.is_absolute() else BACKEND_ROOT / p

    @property
    def ai_models_path(self) -> Path:
        p = Path(self.AI_MODELS_DIR)
        return p if p.is_absolute() else BACKEND_ROOT / p


@lru_cache
def get_settings() -> Settings:
    return Settings()
