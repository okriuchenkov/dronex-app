from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

from app.envfile import env_path


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=env_path(Path(__file__).resolve().parent.parent), extra="ignore")

    database_url: str
    demo_password: str = ""
    flight_scale: float = 1.0
    session_cookie_secure: bool = False
    smtp_host: str = "localhost"
    smtp_port: int = 1025
    smtp_user: str = ""
    smtp_password: str = ""
    smtp_starttls: bool = False
    mail_from: str = "Dronex <onboarding@resend.dev>"
    app_url: str = "http://localhost:3000"
    allowed_origins: str = ""  # comma-separated; empty = the origin of app_url


settings = Settings()
