from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_prefix="HP_", extra="ignore")

    database_url: str = "sqlite+aiosqlite:///./hp.db"
    jwt_secret: str = "development-only-change-me"
    openai_api_key: str = ""
    openai_model: str = "gpt-4o-mini"


settings = Settings()

