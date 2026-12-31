from pydantic_settings import BaseSettings, SettingsConfigDict
from pydantic import Field


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=("../.env", ".env"), env_prefix="HP_", extra="ignore")

    database_url: str = "sqlite+aiosqlite:///./hp.db"
    jwt_secret: str = "development-only-change-me"
    openai_api_key: str = ""
    openai_model: str = "gpt-4o-mini"
    google_client_id: str = Field(default="", validation_alias="GOOGLE_CLIENT_ID")
    google_client_secret: str = Field(default="", validation_alias="GOOGLE_CLIENT_SECRET")
    google_redirect_uri: str = Field(
        default="http://127.0.0.1:8000/api/v1/oauth/google/callback",
        validation_alias="GOOGLE_REDIRECT_URI",
    )
    web_app_url: str = "http://localhost:3000"
    token_encryption_key: str = ""
    local_agent_url: str = "http://127.0.0.1:8765"
    local_agent_token: str = ""


settings = Settings()

