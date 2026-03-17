from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    notion_token: str = ""
    notion_page_id: str = ""
    sync_interval: int = 30  # minutes
    score_threshold: int = 50
    database_url: str = "sqlite+aiosqlite:///./jobs.db"
    greenhouse_enabled: bool = True
    lever_enabled: bool = True

    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8")


settings = Settings()
