from functools import lru_cache
from pathlib import Path
from typing import Annotated, List

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict

# Resolve project root cleanly whether running from backend/ or GreenSched-AI/
BACKEND_DIR = Path(__file__).resolve().parents[2]
PROJECT_ROOT = BACKEND_DIR.parent


class Settings(BaseSettings):
    """Application settings loaded from environment variables or root .env file."""

    model_config = SettingsConfigDict(
        env_file=(str(PROJECT_ROOT / ".env"), str(BACKEND_DIR / ".env")),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    APP_NAME: str = "GreenSched AI"
    APP_VERSION: str = "1.0.0"
    APP_ENV: str = "development"
    DEBUG: bool = True
    LOG_LEVEL: str = "INFO"
    API_V1_PREFIX: str = "/api/v1"

    CORS_ORIGINS: Annotated[List[str], NoDecode] = Field(
        default_factory=lambda: ["http://localhost:5173", "http://127.0.0.1:5173"]
    )

    # SQLite keeps the local demo runnable without installing or configuring a DB server.
    DATABASE_URL: str = f"sqlite:///{(PROJECT_ROOT / 'data' / 'greensched_local.db').as_posix()}"

    ELECTRICITY_MAPS_API_KEY: str = ""
    ELECTRICITY_MAPS_BASE_URL: str = "https://api.electricitymaps.com/v3"
    GRID_API_TIMEOUT_SECONDS: float = 8.0

    # India Energy Atlas (energymap.in)
    INDIA_ENERGY_ATLAS_API_KEY: str = ""
    INDIA_ENERGY_ATLAS_BASE_URL: str = "https://api.energymap.in"
    INDIA_ENERGY_ATLAS_ENABLE_STATE_ENDPOINTS: bool = False

    # Central Electricity Authority via Open Government Data (data.gov.in)
    DATA_GOV_IN_API_KEY: str = ""
    DATA_GOV_IN_BASE_URL: str = "https://api.data.gov.in/resource"
    CEA_GENERATION_RESOURCE_ID: str = ""
    CEA_CAPACITY_RESOURCE_ID: str = ""
    CEA_RENEWABLE_RESOURCE_ID: str = ""
    CEA_CSV_DIR: str = str(PROJECT_ROOT / "data" / "cea")

    # Background Ingestion Scheduler
    ENABLE_INGESTION_SCHEDULER: bool = True
    INGESTION_INTERVAL_MINUTES: int = 15
    STALE_THRESHOLD_MINUTES: int = 90

    MODEL_ARTIFACT_DIR: str = str(PROJECT_ROOT / "ml_models")
    DATA_RAW_DIR: str = str(PROJECT_ROOT / "data" / "raw")
    DATA_PROCESSED_DIR: str = str(PROJECT_ROOT / "data" / "processed")
    LOG_DIR: str = str(PROJECT_ROOT / "logs")

    @field_validator("DEBUG", mode="before")
    @classmethod
    def parse_debug_flag(cls, value: object) -> bool:
        if isinstance(value, bool):
            return value
        if isinstance(value, str):
            normalized = value.strip().lower()
            if normalized in {"1", "true", "yes", "on", "debug", "dev", "development"}:
                return True
            if normalized in {"0", "false", "no", "off", "release", "prod", "production"}:
                return False
        return bool(value)

    @field_validator("CORS_ORIGINS", mode="before")
    @classmethod
    def parse_cors_origins(cls, value: object) -> List[str]:
        if isinstance(value, str):
            return [origin.strip() for origin in value.split(",") if origin.strip()]
        if isinstance(value, list):
            return [str(origin).strip() for origin in value if str(origin).strip()]
        return ["http://localhost:5173"]

    def resolve_path(self, raw_path: str) -> Path:
        path = Path(raw_path)
        if path.is_absolute():
            return path
        return (BACKEND_DIR / path).resolve()

    @property
    def model_dir(self) -> Path:
        return self.resolve_path(self.MODEL_ARTIFACT_DIR)

    @property
    def raw_data_dir(self) -> Path:
        return self.resolve_path(self.DATA_RAW_DIR)

    @property
    def processed_data_dir(self) -> Path:
        return self.resolve_path(self.DATA_PROCESSED_DIR)

    @property
    def log_dir_path(self) -> Path:
        return self.resolve_path(self.LOG_DIR)

    @property
    def cea_csv_dir_path(self) -> Path:
        return self.resolve_path(self.CEA_CSV_DIR)


@lru_cache
def get_settings() -> Settings:
    return Settings()
