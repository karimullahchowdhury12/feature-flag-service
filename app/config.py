from gi.overrides.Gio import Settings
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    #using port 5433
    database_url: str = "postgresql+psycopg://flags:flags@localhost:5433/flags"

settigns = Settings()