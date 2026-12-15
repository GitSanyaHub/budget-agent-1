"""Единые «часы» агента. Для генерации демо-истории время можно подменить."""
from __future__ import annotations

from datetime import datetime
from typing import Callable

_now: Callable[[], datetime] = datetime.now


def now() -> datetime:
    return _now()


def set_now(fn: Callable[[], datetime] | None) -> None:
    global _now
    _now = fn or datetime.now
