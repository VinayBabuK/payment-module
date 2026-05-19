from pydantic_settings import BaseSettings
from functools import lru_cache


class Settings(BaseSettings):
    DATABASE_URL: str = "postgresql+asyncpg://postgres:password@localhost:5432/payment_db"
    SYNC_DATABASE_URL: str = "postgresql+psycopg2://postgres:password@localhost:5432/payment_db"
    SECRET_KEY: str = "changeme"
    ENVIRONMENT: str = "development"
    DEBUG: bool = True

    class Config:
        env_file = ".env"


@lru_cache()
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
