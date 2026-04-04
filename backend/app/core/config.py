from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    app_name: str = "CrossBorder Backend"
    api_v1_prefix: str = "/api/v1"

    database_url: str = "sqlite:///./crossborder.db"
    mongodb_url: str = "mongodb://cb_admin:cb_password@127.0.0.1:27017"
    mongodb_db_name: str = "crossborder"
    redis_url: str = "redis://127.0.0.1:6379/0"
    celery_enabled: bool = False
    celery_broker_url: str = "redis://127.0.0.1:6379/1"
    celery_result_backend: str = "redis://127.0.0.1:6379/2"
    celery_default_queue: str = "crossborder.default"
    api_rate_limit_per_minute: int = 240
    report_list_cache_ttl_seconds: int = 20
    media_root: str = "./media"
    media_base_url: str = "http://127.0.0.1:8000/media"
    storage_backend: str = "local"
    minio_endpoint: str = "127.0.0.1:9000"
    minio_access_key: str = "minioadmin"
    minio_secret_key: str = "minioadmin"
    minio_bucket: str = "crossborder-media"
    minio_secure: bool = False
    minio_public_base_url: str = ""
    upload_max_mb: int = 10
    database_upload_max_mb: int = 50
    competitor_max_items_per_run: int = 50
    competitor_max_retries: int = 2
    competitor_min_interval_minutes: int = 10
    competitor_scrapy_timeout_seconds: int = 45
    competitor_scrapy_user_agent: str = (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/125.0.0.0 Safari/537.36"
    )

    ollama_base_url: str = "http://127.0.0.1:11434"
    ollama_default_model: str = "deepseek-r1:8b"
    ollama_embedding_model: str = "nomic-embed-text:latest"
    ai_provider_preference: str = "langchain"
    ai_generate_retry_count: int = 1
    ai_strict_json_output: bool = True
    ai_async_poll_seconds: int = 1
    ai_task_timeout_seconds: int = 300
    clip_model_name: str = "ViT-B-32"
    clip_pretrained_name: str = "laion2b_s34b_b79k"
    clip_device: str = "auto"
    rag_chunk_size: int = 900
    rag_chunk_overlap: int = 120
    rag_top_k: int = 5

    jwt_secret: str = "replace_me_in_production"
    jwt_algorithm: str = "HS256"
    jwt_expire_minutes: int = 120

    admin_username: str = "admin"
    admin_password: str = "admin123"

    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8")


settings = Settings()
