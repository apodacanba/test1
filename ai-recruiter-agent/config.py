from pydantic_settings import BaseSettings
from pathlib import Path


class Settings(BaseSettings):
    # Anthropic
    anthropic_api_key: str = ""

    # Twilio WhatsApp
    twilio_account_sid: str = ""
    twilio_auth_token: str = ""
    twilio_whatsapp_number: str = "whatsapp:+14155238886"

    # Base de datos
    database_url: str = "sqlite+aiosqlite:///./recruiter.db"

    # Google Calendar
    google_credentials_file: str = "credentials.json"
    google_token_file: str = "token.json"
    recruiter_calendar_id: str = ""

    # Empresa
    company_name: str = "TuEmpresa"
    company_description: str = "Empresa de tecnologia"
    recruiter_name: str = "Recursos Humanos"

    # App
    app_host: str = "0.0.0.0"
    app_port: int = 8000
    public_url: str = "http://localhost:8000"

    # Almacenamiento
    uploads_dir: str = "./uploads"

    class Config:
        env_file = ".env"
        extra = "ignore"


settings = Settings()

# Crear directorio de uploads si no existe
Path(settings.uploads_dir).mkdir(parents=True, exist_ok=True)
