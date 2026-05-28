from __future__ import annotations

import os
from pathlib import Path


BASE_DIR = Path(__file__).resolve().parent.parent


class Settings:
    app_name: str = "SignalDesk"

    @property
    def secret_key(self) -> str:
        return os.getenv("APP_SECRET_KEY", "dev-secret-key-change-me")

    @property
    def database_path(self) -> Path:
        return Path(os.getenv("DATABASE_PATH", BASE_DIR / "telecom_triage.db"))

    @property
    def openai_api_key(self) -> str | None:
        return os.getenv("OPENAI_API_KEY")

    @property
    def codex_model(self) -> str:
        return os.getenv("CODEX_MODEL", "gpt-5.3-codex")

    @property
    def reasoning_model(self) -> str:
        return os.getenv("REASONING_MODEL", "gpt-5.5")

    @property
    def demo_mode(self) -> bool:
        return os.getenv("DEMO_MODE", "true").lower() == "true"


settings = Settings()
