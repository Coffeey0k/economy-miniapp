from pydantic_settings import BaseSettings, SettingsConfigDict

class Settings(BaseSettings):
    bot_token: str = ""
    owner_id: int = 0
    database_url: str = "postgresql+psycopg://ldcoin:change-me@localhost:5432/ldcoin"
    webapp_url: str = "http://localhost:8000"
    telegram_init_data_max_age: int = 86400
    app_env: str = "development"
    model_config = SettingsConfigDict(env_file=".env", extra="ignore", case_sensitive=False)

settings = Settings()
