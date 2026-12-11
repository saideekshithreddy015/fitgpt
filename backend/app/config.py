from pydantic_settings import BaseSettings, SettingsConfigDict

class Settings(BaseSettings):
    app_name: str = "MacroFitGPT"
    database_url: str = "sqlite:///./fitgpt.db"
    secret_key: str = "development-only-change-me"
    access_token_expire_minutes: int = 1440
    usda_fdc_api_key: str | None = None
    gemini_api_key: str | None = None
    gemini_model: str = "gemini-2.5-flash"
    openai_api_key: str | None = None
    openai_model: str = "gpt-6.2-sol"
    groq_api_key: str | None = None
    groq_model: str = "llama-3.3-70b-versatile"
    google_client_id: str | None = None
    google_client_secret: str | None = None
    oauth_redirect_url: str | None = None
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

settings = Settings()
