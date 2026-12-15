"""Настройки агента: читаются из переменных окружения и файлов .env."""
from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent.parent

# .env в репозитории, затем .env уровнем выше (папка курса). Уже заданные переменные не перезаписываются.
load_dotenv(ROOT / ".env")
load_dotenv(ROOT.parent / ".env")


def _env(*names: str, default: str | None = None) -> str | None:
    for name in names:
        value = os.getenv(name)
        if value:
            return value.strip()
    return default


@dataclass(frozen=True)
class Settings:
    deepseek_api_key: str | None
    deepseek_base_url: str
    deepseek_model: str
    storage: str  # "sheets" или "local"
    google_sheet_id: str | None
    google_credentials_file: str | None
    local_db_path: Path
    confidence_threshold: float
    alert_threshold: float

    @property
    def llm_enabled(self) -> bool:
        return bool(self.deepseek_api_key)


def load_settings() -> Settings:
    storage = _env("BUDGET_STORAGE", default=None)
    sheet_id = _env("GOOGLE_SHEET_ID")
    creds = _env("GOOGLE_CREDENTIALS_FILE", "GOOGLE_APPLICATION_CREDENTIALS")
    if storage is None:
        storage = "sheets" if sheet_id and creds else "local"
    return Settings(
        deepseek_api_key=_env("DEEPSEEK_API_KEY", "deepseek", "DEEPSEEK"),
        deepseek_base_url=_env("DEEPSEEK_BASE_URL", default="https://api.deepseek.com"),
        deepseek_model=_env("DEEPSEEK_MODEL", default="deepseek-chat"),
        storage=storage,
        google_sheet_id=sheet_id,
        google_credentials_file=creds,
        local_db_path=Path(_env("BUDGET_DB", default=str(ROOT / "data" / "budget.sqlite"))),
        confidence_threshold=float(_env("CONFIDENCE_THRESHOLD", default="0.75")),
        alert_threshold=float(_env("ALERT_THRESHOLD", default="0.8")),
    )
