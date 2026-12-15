"""Журнал работы агента: каждый этап конвейера пишет запись (успех, предупреждение или ошибка).

Журнал — источник для мониторинга сбоев на дашборде (ДЗ 3).
"""
from __future__ import annotations

import time
import traceback
import uuid
from contextlib import contextmanager

from . import clock

from .storage import Storage

OK, WARN, ERROR = "ok", "warning", "error"


class Journal:
    def __init__(self, storage: Storage, run_id: str | None = None, listener=None):
        self.storage = storage
        self.run_id = run_id or uuid.uuid4().hex[:8]
        self.buffer: list[dict] = []
        self.listener = listener  # необязательный колбэк: получает каждую запись (для живого прогресса в UI)

    def _notify(self, entry: dict) -> None:
        if self.listener:
            try:
                self.listener(entry)
            except Exception:  # сбой интерфейса не должен ронять конвейер
                pass

    def log(self, stage: str, status: str, message: str, duration_ms: float = 0, tokens: int = 0) -> None:
        self.buffer.append({
            "ts": clock.now().strftime("%Y-%m-%d %H:%M:%S"),
            "run_id": self.run_id,
            "stage": stage,
            "status": status,
            "message": message[:500],
            "duration_ms": round(duration_ms),
            "tokens": tokens,
        })
        self._notify(self.buffer[-1])

    @contextmanager
    def stage(self, name: str):
        """Оборачивает этап: время, успех или ошибка с причиной. Ошибка пробрасывается дальше."""
        started = time.perf_counter()
        info: dict = {"message": "", "tokens": 0, "status": OK}
        self._notify({"run_id": self.run_id, "stage": name, "status": "running", "message": "", "duration_ms": 0, "tokens": 0})
        try:
            yield info
        except Exception as exc:
            self.log(name, ERROR, f"{type(exc).__name__}: {exc} | {traceback.format_exc(limit=2)[-200:]}",
                     (time.perf_counter() - started) * 1000, info.get("tokens", 0))
            raise
        else:
            self.log(name, info.get("status", OK), info.get("message", ""),
                     (time.perf_counter() - started) * 1000, info.get("tokens", 0))

    def flush(self) -> None:
        if self.buffer:
            try:
                self.storage.append("Журнал", self.buffer)
            finally:
                self.buffer = []
