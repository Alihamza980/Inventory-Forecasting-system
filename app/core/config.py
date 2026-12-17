"""Application configuration loaded from environment variables (.env)."""
from functools import lru_cache
from pathlib import Path
from urllib.parse import quote_plus

from pydantic import model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    # Application
    APP_NAME: str = "Smart Inventory & Demand Forecasting System"
    APP_ENV: str = "development"
    DEBUG: bool = False
    CURRENCY_SYMBOL: str = "$"

    # Database (MySQL). DB_URL overrides everything (used by automated tests).
    DB_HOST: str = "localhost"
    DB_PORT: int = 3306
    DB_USER: str = "root"
    DB_PASSWORD: str = ""
    DB_NAME: str = "smart_inventory"
    DB_URL: str = ""

    # Security
    SECRET_KEY: str
    ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 480
    COOKIE_NAME: str = "si_access_token"
    COOKIE_SECURE: bool = False
    MAX_LOGIN_ATTEMPTS: int = 5
    LOCKOUT_MINUTES: int = 15

    # Shop details (printed on invoices)
    SHOP_NAME: str = "Smart Inventory Store"
    SHOP_ADDRESS: str = "Karachi, Pakistan"
    SHOP_PHONE: str = ""

    # Returns and uploads
    RETURN_WINDOW_DAYS: int = 30          # sales employees may return within N days
    MAX_IMAGE_MB: int = 2
    UPLOADS_PATH: str = ""                # optional override of the product image folder

    # Inventory planning defaults
    DEFAULT_LEAD_TIME_DAYS: int = 7
    SERVICE_LEVEL_Z: float = 1.65  # ~95% service level

    model_config = SettingsConfigDict(
        env_file=".env", env_file_encoding="utf-8", extra="ignore"
    )

    @model_validator(mode="after")
    def _check_secret(self):
        if self.APP_ENV == "production" and len(self.SECRET_KEY) < 32:
            raise ValueError("SECRET_KEY must be at least 32 characters in production")
        return self

    @property
    def BASE_DIR(self) -> Path:
        """Project root folder (smart_inventory/)."""
        return Path(__file__).resolve().parents[2]

    @property
    def UPLOAD_DIR(self) -> Path:
        """Folder where product images are stored."""
        return Path(self.UPLOADS_PATH) if self.UPLOADS_PATH else self.BASE_DIR / "uploads" / "products"

    @property
    def DATABASE_URL(self) -> str:
        if self.DB_URL:
            return self.DB_URL
        password = quote_plus(self.DB_PASSWORD)
        return (
            f"mysql+pymysql://{self.DB_USER}:{password}"
            f"@{self.DB_HOST}:{self.DB_PORT}/{self.DB_NAME}?charset=utf8mb4"
        )


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
