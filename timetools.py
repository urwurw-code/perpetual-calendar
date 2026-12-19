"""Секундомер, несколько таймеров и обратный отсчёт.

Модель не зависит от Tkinter: интерфейс и трей только читают состояние.
"""

from __future__ import annotations

import json
import time
from dataclasses import dataclass, field


def fmt_clock(seconds: float, show_hours: bool = True) -> str:
    """00:05, 1:02:03 для таймеров; с часами при необходимости."""
    seconds = max(0, int(seconds + 0.999))
    hours, rem = divmod(seconds, 3600)
    minutes, sec = divmod(rem, 60)
    if hours > 0:
        return f"{hours}:{minutes:02d}:{sec:02d}"
    return f"{minutes:02d}:{sec:02d}"


def fmt_stopwatch(seconds: float) -> str:
    centis = int(max(0.0, seconds) * 100)
    hours, rem = divmod(centis, 360000)
    minutes, rem = divmod(rem, 6000)
    sec, cs = divmod(rem, 100)
    return f"{hours:02d}:{minutes:02d}:{sec:02d}.{cs:02d}"


def fmt_span(seconds: float) -> str:
    """Человеческое «2 д 3 ч 15 мин»."""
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


def parse_duration(text: str) -> int:
    """Парсит «90» (секунды), «5:00» (мин:сек) или «1:02:03»."""
    value = text.strip().replace(",", ":").replace(".", ":")
    if not value:
        raise ValueError("Укажите длительность таймера.")
    parts = value.split(":")
    if len(parts) > 3:
        raise ValueError("Формат: ММ:СС или Ч:ММ:СС.")
    try:
        numbers = [int(p) if p.strip() else 0 for p in parts]
    except ValueError as exc:
        raise ValueError("Длительность должна состоять из цифр.") from exc
    if any(n < 0 for n in numbers):
        raise ValueError("Длительность не может быть отрицательной.")
    if len(numbers) == 1:
        seconds = numbers[0]
    elif len(numbers) == 2:
        seconds = numbers[0] * 60 + numbers[1]
    else:
        seconds = numbers[0] * 3600 + numbers[1] * 60 + numbers[2]
    if seconds <= 0:
        raise ValueError("Длительность должна быть больше нуля.")
    if seconds > 100 * 24 * 3600:
        raise ValueError("Слишком большая длительность (максимум 100 дней).")
    return seconds


class Stopwatch:
    def __init__(self) -> None:
        self.accumulated = 0.0
        self.started_at: float | None = None
        self.laps: list[float] = []

    @property
    def running(self) -> bool:
        return self.started_at is not None

    def elapsed(self) -> float:
        if self.started_at is None:
            return self.accumulated
        return self.accumulated + (time.monotonic() - self.started_at)

    def start(self) -> None:
        if self.started_at is None:
            self.started_at = time.monotonic()

    def pause(self) -> None:
        if self.started_at is not None:
            self.accumulated += time.monotonic() - self.started_at
            self.started_at = None

    def toggle(self) -> None:
        if self.running:
            self.pause()
        else:
            self.start()

    def reset(self) -> None:
        self.accumulated = 0.0
        self.started_at = None
        self.laps.clear()

    def lap(self) -> float:
        current = self.elapsed()
        self.laps.append(current)
        return current

    def lap_delta(self, index: int) -> float:
        previous = self.laps[index - 1] if index > 0 else 0.0
        return self.laps[index] - previous

    def to_dict(self) -> dict:
        return {"laps": list(self.laps)}


@dataclass
class TimerItem:
    id: int
    name: str
    note: str
    total: int
    remaining: float
    state: str = "idle"  # idle | running | paused | done
    end_at: float = 0.0
    finished_at: str = ""

    @property
    def running(self) -> bool:
        return self.state == "running"

    @property
    def title(self) -> str:
        return self.name.strip() or f"Таймер {self.id}"

    def status_text(self) -> str:
        return {
            "idle": "готов",
            "running": "идёт",
            "paused": "пауза",
            "done": "завершён",
        }.get(self.state, self.state)

    def label(self) -> str:
        text = f"{self.title}: {fmt_clock(self.remaining)}"
        if self.note.strip():
            text += f" — {self.note.strip()}"
        return text

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "name": self.name,
            "note": self.note,
            "total": self.total,
            "remaining": self.remaining,
            "state": self.state,
            "end_at": self.end_at,
            "finished_at": self.finished_at,
        }

    @classmethod
    def from_dict(cls, data: dict) -> "TimerItem":
        return cls(
            id=int(data.get("id", 0)),
            name=str(data.get("name", "")),
            note=str(data.get("note", "")),
            total=int(data.get("total", 0)),
            remaining=float(data.get("remaining", 0)),
            state=str(data.get("state", "idle")),
            end_at=float(data.get("end_at", 0)),
            finished_at=str(data.get("finished_at", "")),
        )


class TimeTools:
    def __init__(self) -> None:
        self.stopwatch = Stopwatch()
        self.timers: list[TimerItem] = []
        self._next_id = 1
        self._last_tick = time.time()

    # ---------- таймеры ----------

    def add_timer(self, name: str, note: str, seconds: int) -> TimerItem:
        item = TimerItem(
            id=self._next_id,
            name=name.strip(),
            note=note.strip(),
            total=max(1, int(seconds)),
            remaining=float(max(1, int(seconds))),
        )
        self._next_id += 1
        self.timers.append(item)
        return item

    def remove_timer(self, timer_id: int) -> None:
        self.timers = [t for t in self.timers if t.id != timer_id]

    def find(self, timer_id: int) -> TimerItem | None:
        for timer in self.timers:
            if timer.id == timer_id:
                return timer
        return None

    def start(self, timer_id: int) -> None:
        item = self.find(timer_id)
        if item is None:
            return
        if item.state == "done" or item.remaining <= 0:
            item.remaining = float(item.total)
        item.state = "running"
        item.end_at = time.time() + item.remaining
        item.finished_at = ""

    def pause(self, timer_id: int) -> None:
        item = self.find(timer_id)
        if item is None or item.state != "running":
            return
        item.remaining = max(0.0, item.end_at - time.time())
        item.state = "paused"

    def reset(self, timer_id: int) -> None:
        item = self.find(timer_id)
        if item is None:
            return
        item.remaining = float(item.total)
        item.state = "idle"
        item.end_at = 0.0
        item.finished_at = ""

    def add_time(self, timer_id: int, seconds: int) -> None:
        item = self.find(timer_id)
        if item is None:
            return
        if item.state == "running":
            item.end_at += seconds
            item.remaining = max(0.0, item.end_at - time.time())
        else:
            item.remaining = max(1.0, item.remaining + seconds)
            if item.remaining > item.total:
                item.total = int(item.remaining)
        if item.remaining > 0 and item.state == "done":
            item.state = "paused"
            item.finished_at = ""

    def running_timers(self) -> list[TimerItem]:
        return sorted(
            (t for t in self.timers if t.running),
            key=lambda t: t.remaining,
        )

    def tick(self, now: float | None = None) -> list[TimerItem]:
        """Обновляет отсчёт. Возвращает таймеры, завершившиеся в этот тик."""
        now = time.time() if now is None else now
        finished: list[TimerItem] = []
        for item in self.timers:
            if item.state != "running":
                continue
            remaining = item.end_at - now
            if remaining <= 0:
                item.remaining = 0.0
                item.state = "done"
                item.finished_at = time.strftime("%Y-%m-%d %H:%M:%S")
                finished.append(item)
            else:
                item.remaining = remaining
        self._last_tick = now
        return finished

    def active_summary(self, limit: int = 4) -> list[str]:
        items = self.running_timers()
        return [t.label() for t in items[:limit]]

    # ---------- сериализация ----------

    def to_dict(self) -> dict:
        return {
            "next_id": self._next_id,
            "timers": [t.to_dict() for t in self.timers],
        }

    def to_json(self) -> str:
        return json.dumps(self.to_dict(), ensure_ascii=False)

    def load_json(self, raw: str) -> None:
        if not raw.strip():
            return
        try:
            data = json.loads(raw)
        except (ValueError, TypeError):
            return
        timers = []
        for item in data.get("timers", []):
            try:
                timers.append(TimerItem.from_dict(item))
            except (TypeError, ValueError):
                continue
        self.timers = timers
        max_id = max((t.id for t in timers), default=0)
        self._next_id = max(int(data.get("next_id", 1)), max_id + 1)
        # Пока приложение было закрыто, таймеры могли истечь.
        self.tick()
