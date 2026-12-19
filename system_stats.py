"""Время работы компьютера и статистика сессий."""

from __future__ import annotations

import sys
import time
from datetime import datetime, timedelta


def uptime_seconds() -> float:
    """Сколько секунд работает компьютер (Windows: GetTickCount64)."""
    if sys.platform == "win32":
        try:
            import ctypes
            func = ctypes.windll.kernel32.GetTickCount64
            func.restype = ctypes.c_ulonglong
            return float(func()) / 1000.0
        except Exception:  # noqa: BLE001
            pass
    return time.monotonic()


def boot_time() -> datetime:
    return datetime.now() - timedelta(seconds=uptime_seconds())


def fmt_span(seconds: float) -> str:
    seconds = max(0, int(seconds))
    days, rem = divmod(seconds, 86400)
    hours, rem = divmod(rem, 3600)
    minutes, sec = divmod(rem, 60)
    parts = []
    if days:
        parts.append(f"{days} д")
    if hours or days:
        parts.append(f"{hours} ч")
    if minutes or hours or days:
        parts.append(f"{minutes} мин")
    if not parts:
        parts.append(f"{sec} с")
    return " ".join(parts)
