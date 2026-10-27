from pathlib import Path
from pydantic_settings import BaseSettings, SettingsConfigDict


class AppSettings(BaseSettings):
    """Application settings loaded from .env file."""

    telegram_bot_token: str
    gemini_api_key: str
    network_output_dir: Path = Path(r"Z:\automations\pdf")
    temp_storage_dir: Path = Path("temp_processing")
    gemini_model: str = "gemini-2.0-flash"

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore"
    )


settings = AppSettings()