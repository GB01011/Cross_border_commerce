from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    app_name: str = "CrossBorder Backend"
    api_v1_prefix: str = "/api/v1"

    database_url: str = "sqlite:///./crossborder.db"
    mongodb_url: str = "mongodb://cb_admin:cb_password@127.0.0.1:27017"
    mongodb_db_name: str = "crossborder"
    media_root: str = "./media"
    media_base_url: str = "http://127.0.0.1:8000/media"
    upload_max_mb: int = 10
    database_upload_max_mb: int = 50
    competitor_max_items_per_run: int = 50
    competitor_max_retries: int = 2
    competitor_min_interval_minutes: int = 10

    ollama_base_url: str = "http://127.0.0.1:11434"
    ollama_default_model: str = "deepseek-r1:8b"
    ollama_embedding_model: str = "nomic-embed-text:latest"
    ai_async_poll_seconds: int = 1
    ai_task_timeout_seconds: int = 300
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
