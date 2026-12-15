from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

from app.envfile import env_path


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=env_path(Path(__file__).resolve().parent.parent), extra="ignore")

    database_url: str
    demo_password: str = ""
    flight_scale: float = 1.0
    session_cookie_secure: bool = False


settings = Settings()
