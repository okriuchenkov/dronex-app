from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

from app.envfile import env_path


class Settings(BaseSettings):
    # hide_input_in_errors: a validation error would otherwise print input_value, i.e. every setting, secrets included.
    model_config = SettingsConfigDict(
        env_file=env_path(Path(__file__).resolve().parent.parent), extra="ignore", hide_input_in_errors=True
    )

    database_url: str
    demo_password: str = ""
    flight_scale: float = 1.0
    fleet_size: int = 5  # drones of the shared fleet; seed_catalog adds missing ones and never deletes any
    session_cookie_secure: bool = False
    smtp_host: str = "localhost"
    smtp_port: int = 1025
    smtp_user: str = ""
    smtp_password: str = ""
    smtp_starttls: bool = False
    mail_from: str = "Dronex <onboarding@resend.dev>"
    resend_api_key: str = ""  # set = letters go over Resend HTTP API instead of SMTP
    app_url: str = "http://localhost:3000"
    rate_limit_ip_factor: float = 1  # multiplies only the per-IP attempt limits (e2e: all tests share one IP)
    allowed_origins: str = ""  # comma-separated; empty = the origin of app_url
    public_ws_url: str = ""  # /ws as the browser reaches it (wss://<Render>/ws); empty = ws://localhost:8000/ws
    proxy_secret: str = ""  # shared with the Next proxy; set = only requests carrying it reach the API (but /api/health)
    mono_token: str = ""  # plata by mono X-Token (test token from api.monobank.ua); empty = paying with mono is off (503)
    mono_api_url: str = "https://api.monobank.ua"
    mono_uah_per_usd: float = 41.5  # fixed UAH per $ for mono invoices (test mode: a round rate near the market, not a live one)
    gemini_api_key: str = ""  # Gemini API (free tier); empty = the assistant is off (503) unless assistant_model is "test"
    assistant_model: str = "google:gemini-3.5-flash-lite"  # "test" = the scripted offline model (tests, e2e)
    # Embeddings of the delivery rules (app/rules), with gemini_api_key; off when assistant_model is "test" or no key
    rules_embedding_model: str = "google:gemini-embedding-2"
    rules_min_similarity: float = 0.65  # real-model check 2026-12-19: right sections 0.69-0.83, others up to 0.60 (handover m6)
    assistant_demo_only: bool = True  # only "Try demo" accounts may chat (their data is generated)
    # Langfuse tracing of demo accounts' chat turns (app/tracing.py); off unless both keys are set
    langfuse_public_key: str = ""
    langfuse_secret_key: str = ""
    langfuse_host: str = ""  # empty = https://cloud.langfuse.com (EU)


settings = Settings()
