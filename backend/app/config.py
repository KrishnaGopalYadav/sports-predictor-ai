from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    app_name: str = "Sports Predictor AI"
    app_env: str = "local"
    database_url: str = "postgresql+psycopg://sports:sports_local_dev@postgres:5432/sports_predictor"
    cors_allowed_origins: str = "http://localhost:3000,http://127.0.0.1:3000,http://localhost:3001,http://localhost:3011"
    release_version: str = "0.1.0"
    minimum_mobile_version: str = "0.1.0"
    android_store_url: str = ""
    ios_store_url: str = ""
    release_notes_url: str = ""

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")


settings = Settings()
