from pydantic_settings import BaseSettings, SettingsConfigDict

class Settings(BaseSettings):
    app_name: str = "MacroFit"
    database_url: str = "sqlite:///./fitgpt.db"
    secret_key: str = "development-only-change-me"
    access_token_expire_minutes: int = 1440
    groq_api_key: str | None = None
    groq_model: str = "llama-3.3-70b-versatile"
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

settings = Settings()
