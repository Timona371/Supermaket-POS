from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    APP_NAME: str = "SwiftMart POS API"
    ENVIRONMENT: str = "development"
    FRONTEND_URL: str = "http://localhost:3000"

    DATABASE_URL: str = "postgresql+asyncpg://timon@/swiftmart?host=/var/run/postgresql"

    SECRET_KEY: str = "dev-secret-key-change-me"
    ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 480

    TAX_RATE: float = 0.16
    GOLD_DISCOUNT: float = 0.10
    SILVER_DISCOUNT: float = 0.05
    BRONZE_DISCOUNT: float = 0.00
    GOLD_THRESHOLD: int = 1000
    SILVER_THRESHOLD: int = 500
    LOYALTY_POINTS_PER_DOLLAR: float = 1.0

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=True,
        extra="ignore",
    )


settings = Settings()
