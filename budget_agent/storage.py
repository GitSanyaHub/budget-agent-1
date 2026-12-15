"""Хранилище: Google Sheets (основное) или локальный SQLite (для разработки и тестов).

Каждая таблица — отдельный лист Google Sheets с теми же колонками.
"""
from __future__ import annotations

import sqlite3
import time
from abc import ABC, abstractmethod
from pathlib import Path

import pandas as pd

from .config import Settings

TABLES: dict[str, list[str]] = {
    "Операции": [
        "id", "bank", "date", "amount", "description", "account", "bank_category", "ref",
        "merchant", "op_type", "category", "source", "confidence", "status", "link_id",
        "ai_category", "ai_confidence", "run_id", "loaded_at",
    ],
    "Правила": ["merchant", "op_type", "category", "source", "created_at", "hits"],
    "Лимиты": ["category", "monthly_limit", "updated_at"],
    "Вопросы": ["id", "merchant", "tx_count", "sample", "options", "status", "answer", "created_at", "answered_at",
                "run_id", "ai_guess"],
    "Журнал": ["ts", "run_id", "stage", "status", "message", "duration_ms", "tokens"],
    "Загрузки": [
        "ts", "run_id", "bank", "file_name", "period", "ops_in_file", "ops_new",
        "reconciliation", "difference", "explanation",
    ],
}
NUMERIC = {"amount", "confidence", "ai_confidence", "hits", "monthly_limit", "tx_count", "duration_ms", "tokens",
           "ops_in_file", "ops_new", "difference"}


def _normalize(table: str, df: pd.DataFrame) -> pd.DataFrame:
    cols = TABLES[table]
    for col in cols:
        if col not in df.columns:
            df[col] = None
    df = df[cols].copy()
    for col in cols:
        if col in NUMERIC:
            df[col] = pd.to_numeric(df[col].replace("", None), errors="coerce")
        else:
            df[col] = df[col].fillna("").astype(str)
    return df


class Storage(ABC):
    name = "base"

    @abstractmethod
    def _read(self, table: str) -> pd.DataFrame: ...

    @abstractmethod
    def _write(self, table: str, df: pd.DataFrame) -> None: ...

    @abstractmethod
    def _append(self, table: str, df: pd.DataFrame) -> None: ...

    def load(self, table: str) -> pd.DataFrame:
        return _normalize(table, self._read(table))

    def replace(self, table: str, df: pd.DataFrame) -> None:
        self._write(table, _normalize(table, df))

    def append(self, table: str, rows: list[dict]) -> None:
        if rows:
            self._append(table, _normalize(table, pd.DataFrame(rows)))


class LocalStorage(Storage):
    name = "SQLite (локально)"

    def __init__(self, path: Path):
        path.parent.mkdir(parents=True, exist_ok=True)
        self.path = path

    def _conn(self) -> sqlite3.Connection:
        return sqlite3.connect(self.path)

    def _read(self, table: str) -> pd.DataFrame:
        with self._conn() as conn:
            exists = conn.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (table,)).fetchone()
            if not exists:
                return pd.DataFrame(columns=TABLES[table])
            return pd.read_sql_query(f'SELECT * FROM "{table}"', conn)

    def _write(self, table: str, df: pd.DataFrame) -> None:
        with self._conn() as conn:
            df.to_sql(table, conn, if_exists="replace", index=False)

    def _append(self, table: str, df: pd.DataFrame) -> None:
        with self._conn() as conn:
            existing = [r[1] for r in conn.execute(f'PRAGMA table_info("{table}")')]
            for col in df.columns:  # база от старой версии: добавляем новые колонки
                if existing and col not in existing:
                    conn.execute(f'ALTER TABLE "{table}" ADD COLUMN "{col}"')
            df.to_sql(table, conn, if_exists="append", index=False)


class SheetsStorage(Storage):
    """Google Sheets через сервисный аккаунт. Таблица должна быть открыта на e-mail сервисного аккаунта."""

    name = "Google Sheets"

    def __init__(self, sheet_id: str, credentials_file: str):
        import gspread

        self._gc = gspread.service_account(filename=credentials_file)
        self._book = self._gc.open_by_key(sheet_id)
        self._cache: dict[str, pd.DataFrame] = {}
        existing = {ws.title for ws in self._book.worksheets()}
        for table, cols in TABLES.items():
            if table not in existing:
                ws = self._book.add_worksheet(title=table, rows=100, cols=len(cols))
                ws.update([cols], "A1")

    @property
    def url(self) -> str:
        return self._book.url

    def _ws(self, table: str):
        return self._book.worksheet(table)

    def _retry(self, fn, *args, **kwargs):
        from gspread.exceptions import APIError

        for attempt in range(4):
            try:
                return fn(*args, **kwargs)
            except APIError as exc:  # квоты Google API: ждём и повторяем
                if attempt == 3 or getattr(exc, "code", 0) not in (429, 500, 503):
                    raise
                time.sleep(2 ** attempt * 5)

    def _read(self, table: str) -> pd.DataFrame:
        if table in self._cache:
            return self._cache[table].copy()
        values = self._retry(self._ws(table).get_all_values)
        if not values:
            df = pd.DataFrame(columns=TABLES[table])
        else:
            df = pd.DataFrame(values[1:], columns=values[0])
        self._cache[table] = df
        return df.copy()

    @staticmethod
    def _to_values(df: pd.DataFrame) -> list[list]:
        out = df.astype(object).where(pd.notna(df), "")
        return [list(df.columns)] + out.values.tolist()

    def _write(self, table: str, df: pd.DataFrame) -> None:
        ws = self._ws(table)
        values = self._to_values(df)
        self._retry(ws.clear)
        if ws.row_count < len(values) + 10:
            self._retry(ws.resize, rows=len(values) + 100)
        self._retry(ws.update, values, "A1", value_input_option="RAW")
        self._cache[table] = df.astype(str)

    def _append(self, table: str, df: pd.DataFrame) -> None:
        ws = self._ws(table)
        rows = self._to_values(df)[1:]
        self._retry(ws.append_rows, rows, value_input_option="RAW")
        self._cache.pop(table, None)


def make_storage(settings: Settings) -> Storage:
    if settings.storage == "sheets":
        if not (settings.google_sheet_id and settings.google_credentials_file):
            raise RuntimeError("Для Google Sheets нужны GOOGLE_SHEET_ID и GOOGLE_CREDENTIALS_FILE в .env")
        return SheetsStorage(settings.google_sheet_id, settings.google_credentials_file)
    return LocalStorage(settings.local_db_path)
