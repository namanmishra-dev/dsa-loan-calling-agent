from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

ROOT = Path(__file__).resolve().parent.parent


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=ROOT / ".env", env_file_encoding="utf-8", extra="ignore")

    twilio_account_sid: str = ""
    twilio_auth_token: str = ""
    twilio_phone_number: str = ""
    public_base_url: str = ""
    agent_name: str = "Priya"
    company_name: str = "QuickLoan DSA"
    call_delay_seconds: int = 30
    message_channel: str = "sms"  # sms | whatsapp
    twilio_whatsapp_from: str = "whatsapp:+14155238886"

    elevenlabs_api_key: str = ""
    elevenlabs_voice_id: str = "cgSgspJ2msm6clMCxTme"  # Default: Professional voice (Rachel)
    admin_notification_phone: str = ""

    data_dir: Path = ROOT / "data"
    config_dir: Path = ROOT / "config"
    audio_cache_dir: Path = ROOT / "data" / "audio_cache"
    loan_config_path: Path = ROOT / "config" / "loan_products.yaml"
    contacts_path: Path = ROOT / "data" / "contacts.csv"
    results_path: Path = ROOT / "data" / "call_results.csv"


@lru_cache
def get_settings() -> Settings:
    return Settings()
