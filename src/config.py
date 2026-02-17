from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    # App
    app_name: str = "SportsApp"
    debug: bool = False

    # Database (async - FastAPI)
    database_url: str = "postgresql+asyncpg://sportsapp:sportsapp@localhost:5432/sportsapp"
    database_pool_size: int = 20
    database_max_overflow: int = 10

    # Database (sync - Celery workers)
    database_url_sync: str = (
        "postgresql+psycopg2://sportsapp:sportsapp@localhost:5432/sportsapp"
    )

    # Redis
    redis_url: str = "redis://localhost:6379/0"
    cache_ttl_seconds: int = 3600

    # Celery
    celery_broker_url: str = "redis://localhost:6379/1"
    celery_result_backend: str = "redis://localhost:6379/2"

    # ML
    model_artifacts_dir: str = "src/ml/artifacts"

    # Data Ingestion
    statcast_chunk_days: int = 7
    daily_ingestion_enabled: bool = True

    model_config = {"env_file": ".env", "env_file_encoding": "utf-8"}


settings = Settings()
