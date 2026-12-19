"""Хранение заметок и напоминаний в SQLite."""

from __future__ import annotations

import calendar
import json
import os
import shutil
import sqlite3
import sys
from dataclasses import dataclass, field
from datetime import date, datetime, time, timedelta
from pathlib import Path
from typing import Iterable

from phonebook import Contact

APP_NAME = "PerpetualCalendar"

# Повторы напоминаний: «once» — однократно, «yearly» — каждый год,
# «monthly» — каждый месяц, «weekly» — каждую неделю.
REPEAT_ONCE = "once"
REPEAT_YEARLY = "yearly"
REPEAT_MONTHLY = "monthly"
REPEAT_WEEKLY = "weekly"

REPEAT_LABELS: dict[str, str] = {
    REPEAT_ONCE: "один раз",
    REPEAT_YEARLY: "каждый год",
    REPEAT_MONTHLY: "каждый месяц",
    REPEAT_WEEKLY: "каждую неделю",
}

VALID_REPEATS = (REPEAT_ONCE, REPEAT_YEARLY, REPEAT_MONTHLY, REPEAT_WEEKLY)


def days_in_month(year: int, month: int) -> int:
    """Количество дней в месяце года (с учётом високосности)."""
    return calendar.monthrange(year, month)[1]


def app_dir() -> Path:
    """Папка рядом с exe (или с исходниками при запуске из Python)."""
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parent


def legacy_data_dir() -> Path | None:
    """Прежнее место хранения данных (для однократного переноса)."""
    if sys.platform == "win32":
        base = os.environ.get("APPDATA") or str(Path.home())
        return Path(base) / APP_NAME
    if sys.platform == "darwin":
        return Path.home() / "Library" / "Application Support" / APP_NAME
    base = os.environ.get("XDG_DATA_HOME") or str(Path.home() / ".local" / "share")
    return Path(base) / APP_NAME


def data_dir() -> Path:
    override = os.environ.get("PERPETUAL_CALENDAR_DATA")
    if override:
        path = Path(override).expanduser()
    else:
        path = app_dir()
    path.mkdir(parents=True, exist_ok=True)
    return path


def _migrate_legacy_db(target: Path) -> None:
    """Если базы рядом с exe ещё нет, копируем её из старой папки AppData."""
    if target.exists() or os.environ.get("PERPETUAL_CALENDAR_DATA"):
        return
    old_dir = legacy_data_dir()
    if not old_dir:
        return
    old = old_dir / "calendar.db"
    try:
        if old.exists():
            shutil.copy2(old, target)
    except OSError:
        pass


DB_PATH = data_dir() / "calendar.db"


@dataclass
class Reminder:
    id: int
    anchor: date
    at: time
    text: str
    repeat: str  # "once" | "yearly" | "monthly" | "weekly"
    last_fired: str | None
    created: str

    @property
    def is_once(self) -> bool:
        return self.repeat == REPEAT_ONCE

    @property
    def is_yearly(self) -> bool:
        return self.repeat == REPEAT_YEARLY

    @property
    def is_monthly(self) -> bool:
        return self.repeat == REPEAT_MONTHLY

    @property
    def is_weekly(self) -> bool:
        return self.repeat == REPEAT_WEEKLY

    def occurrence_in_year(self, year: int) -> date | None:
        """Дата, на которую напоминание сработает в заданном году."""
        if self.repeat == REPEAT_ONCE:
            return self.anchor if self.anchor.year == year else None
        if self.repeat == REPEAT_YEARLY:
            try:
                return self.anchor.replace(year=year)
            except ValueError:  # 29 февраля в невисокосный год
                return date(year, 2, 28)
        if self.repeat == REPEAT_MONTHLY:
            # тот же день месяца, но не больше, чем есть в месяце
            return date(year, self.anchor.month, min(self.anchor.day, days_in_month(year, self.anchor.month)))
        # weekly: первый день недели (шаг 7 дней) внутри года
        first = date(year, 1, 1)
        delta = (first - self.anchor).days
        step = 7
        k = 0 if delta <= 0 else -(-delta // step)
        occ = self.anchor + timedelta(days=step * k)
        end = date(year, 12, 31)
        if occ > end:
            return None
        return occ

    def occurrence(self, year: int) -> datetime:
        d = self.occurrence_in_year(year) or self.anchor
        return datetime.combine(d, self.at)

    def next_occurrence(self, after: datetime | None = None) -> datetime:
        """Ближайшее следующее наступление после момента `after`."""
        after = after or datetime.now()
        if self.repeat == REPEAT_ONCE:
            return datetime.combine(self.anchor, self.at)
        if self.repeat == REPEAT_YEARLY:
            for year in (after.year, after.year + 1):
                occ = self.occurrence(year)
                if occ >= after:
                    return occ
            return self.occurrence(after.year + 2)
        if self.repeat == REPEAT_MONTHLY:
            year, month = after.year, after.month
            for _ in range(12000):  # сколько угодно, до ближайшего будущего
                occ = datetime.combine(
                    date(year, month, min(self.anchor.day, days_in_month(year, month))),
                    self.at,
                )
                if occ >= after:
                    return occ
                month += 1
                if month > 12:
                    month, year = 1, year + 1
            raise RuntimeError("monthly reminder does not converge")
        # weekly: каждые 7 дней от даты напоминания
        base = datetime.combine(self.anchor, self.at)
        delta = after - base
        total = delta.days * 86400 + delta.seconds
        k = max(0, -(-total // (7 * 86400)))  # ceil
        occ = base + timedelta(weeks=k)
        if occ < after:
            occ = base + timedelta(weeks=k + 1)
        return occ

    def most_recent_occurrence(self, now: datetime | None = None) -> datetime:
        now = now or datetime.now()
        if self.repeat == REPEAT_ONCE:
            return datetime.combine(self.anchor, self.at)
        if self.repeat == REPEAT_YEARLY:
            occ = self.occurrence(now.year)
            if occ > now:
                occ = self.occurrence(now.year - 1)
            return occ
        if self.repeat == REPEAT_MONTHLY:
            year, month = now.year, now.month
            for _ in range(12000):
                occ = datetime.combine(
                    date(year, month, min(self.anchor.day, days_in_month(year, month))),
                    self.at,
                )
                if occ <= now:
                    return occ
                if month == 1:
                    year, month = year - 1, 12
                else:
                    month -= 1
            raise RuntimeError("monthly reminder does not converge")
        # weekly
        base = datetime.combine(self.anchor, self.at)
        delta = now - base
        total = delta.days * 86400 + delta.seconds
        k = max(0, -(-total // (7 * 86400)))  # ceil
        occ = base + timedelta(weeks=k)
        while occ > now and k > 0:
            k -= 1
            occ = base + timedelta(weeks=k)
        return occ

    def repeat_text(self) -> str:
        return REPEAT_LABELS.get(self.repeat, REPEAT_LABELS[REPEAT_ONCE])


@dataclass
class DayHighlight:
    """Группа дней с общей текстовой пометкой и цветом."""

    id: int
    label: str
    color: str
    dates: tuple[date, ...]
    created: str
    updated: str
    colors: dict[date, str] = field(default_factory=dict)

    def contains(self, d: date) -> bool:
        return d in self.dates

    def color_for(self, d: date) -> str:
        """Цвет конкретного дня: свой или общий цвет группы."""
        return self.colors.get(d, self.color)

    def has_own_color(self, d: date) -> bool:
        return d in self.colors

    def range_text(self) -> str:
        if not self.dates:
            return ""
        first, last = self.dates[0], self.dates[-1]
        if first == last:
            return first.strftime("%d.%m.%Y")
        return f"{first.strftime('%d.%m.%Y')} — {last.strftime('%d.%m.%Y')}"


class Database:
    def __init__(self, path: Path | str | None = None):
        if path is None:
            _migrate_legacy_db(DB_PATH)
        self.path = Path(path) if path else DB_PATH
        self.conn = sqlite3.connect(self.path)
        self.conn.row_factory = sqlite3.Row
        self._migrate()

    def _migrate(self) -> None:
        self.conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS notes (
                date    TEXT PRIMARY KEY,
                text    TEXT NOT NULL,
                updated TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS reminders (
                id         INTEGER PRIMARY KEY AUTOINCREMENT,
                date       TEXT NOT NULL,
                time       TEXT NOT NULL,
                text       TEXT NOT NULL,
                repeat     TEXT NOT NULL,
                last_fired TEXT,
                created    TEXT NOT NULL
            );
            CREATE INDEX IF NOT EXISTS idx_reminders_date ON reminders(date);
            CREATE TABLE IF NOT EXISTS settings (
                key   TEXT PRIMARY KEY,
                value TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS contacts (
                id      INTEGER PRIMARY KEY AUTOINCREMENT,
                name    TEXT NOT NULL DEFAULT '',
                phones  TEXT NOT NULL DEFAULT '[]',
                emails  TEXT NOT NULL DEFAULT '[]',
                note    TEXT NOT NULL DEFAULT '',
                updated TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS sessions (
                id       INTEGER PRIMARY KEY AUTOINCREMENT,
                started  TEXT NOT NULL,
                ended    TEXT,
                duration INTEGER NOT NULL DEFAULT 0
            );
            CREATE TABLE IF NOT EXISTS highlights (
                id      INTEGER PRIMARY KEY AUTOINCREMENT,
                label   TEXT NOT NULL DEFAULT '',
                color   TEXT NOT NULL DEFAULT '#bfdbfe',
                dates   TEXT NOT NULL,
                colors  TEXT NOT NULL DEFAULT '{}',
                created TEXT NOT NULL,
                updated TEXT NOT NULL
            );
            """
        )
        columns = {
            row["name"]
            for row in self.conn.execute("PRAGMA table_info(highlights)")
        }
        if "colors" not in columns:
            self.conn.execute(
                "ALTER TABLE highlights ADD COLUMN colors TEXT NOT NULL DEFAULT '{}'"
            )
        self.conn.commit()

    # ---------- заметки ----------

    def get_note(self, d: date) -> str:
        row = self.conn.execute(
            "SELECT text FROM notes WHERE date = ?", (d.isoformat(),)
        ).fetchone()
        return row["text"] if row else ""

    def set_note(self, d: date, text: str) -> None:
        text = text.strip()
        if text:
            self.conn.execute(
                "INSERT INTO notes(date, text, updated) VALUES(?,?,?) "
                "ON CONFLICT(date) DO UPDATE SET text=excluded.text, updated=excluded.updated",
                (d.isoformat(), text, datetime.now().isoformat(timespec="seconds")),
            )
        else:
            self.conn.execute("DELETE FROM notes WHERE date = ?", (d.isoformat(),))
        self.conn.commit()

    def notes_for_year(self, year: int) -> dict[date, str]:
        rows = self.conn.execute(
            "SELECT date, text FROM notes WHERE date >= ? AND date <= ?",
            (f"{year:04d}-01-01", f"{year:04d}-12-31"),
        ).fetchall()
        return {date.fromisoformat(r["date"]): r["text"] for r in rows}

    # ---------- выделения дней ----------

    @staticmethod
    def _parse_highlight_dates(raw: str) -> tuple[date, ...]:
        try:
            values = json.loads(raw or "[]")
        except (ValueError, TypeError):
            return ()
        days: set[date] = set()
        for value in values if isinstance(values, list) else []:
            try:
                days.add(date.fromisoformat(str(value)))
            except (ValueError, TypeError):
                continue
        return tuple(sorted(days))

    @staticmethod
    def _parse_highlight_colors(raw: str) -> dict[date, str]:
        try:
            values = json.loads(raw or "{}")
        except (ValueError, TypeError):
            return {}
        if not isinstance(values, dict):
            return {}
        result: dict[date, str] = {}
        for key, color in values.items():
            try:
                result[date.fromisoformat(str(key))] = str(color)
            except (ValueError, TypeError):
                continue
        return result

    def _row_to_highlight(self, row: sqlite3.Row) -> DayHighlight:
        return DayHighlight(
            id=row["id"],
            label=row["label"],
            color=row["color"],
            dates=self._parse_highlight_dates(row["dates"]),
            created=row["created"],
            updated=row["updated"],
            colors=self._parse_highlight_colors(row["colors"]),
        )

    def all_highlights(self) -> list[DayHighlight]:
        rows = self.conn.execute(
            "SELECT * FROM highlights ORDER BY id").fetchall()
        return [self._row_to_highlight(r) for r in rows]

    def add_highlight(self, label: str, color: str, dates: Iterable[date]) -> int:
        days = sorted({d for d in dates})
        if not days:
            raise ValueError("highlight needs at least one date")
        # Один день может быть только в одной группе: убираем пересечения.
        self._detach_dates(set(days), keep_id=None)
        now = datetime.now().isoformat(timespec="seconds")
        cur = self.conn.execute(
            "INSERT INTO highlights(label, color, dates, colors, created, updated) "
            "VALUES(?,?,?,?,?,?)",
            (
                label.strip(),
                color,
                json.dumps([d.isoformat() for d in days]),
                "{}",
                now,
                now,
            ),
        )
        self.conn.commit()
        return int(cur.lastrowid)

    def update_highlight(
        self,
        highlight_id: int,
        label: str | None = None,
        color: str | None = None,
        dates: Iterable[date] | None = None,
        colors: dict[date, str] | None = None,
        apply_color_to_all: bool = False,
    ) -> None:
        row = self.conn.execute(
            "SELECT * FROM highlights WHERE id = ?", (highlight_id,)
        ).fetchone()
        if row is None:
            return
        current = self._row_to_highlight(row)
        new_label = current.label if label is None else label.strip()
        new_color = current.color if color is None else color
        new_dates = (
            current.dates if dates is None
            else tuple(sorted({d for d in dates}))
        )
        if not new_dates:
            self.delete_highlight(highlight_id)
            return
        days = set(new_dates)
        if apply_color_to_all:
            new_colors: dict[date, str] = {}
        elif colors is None:
            new_colors = {
                d: c for d, c in current.colors.items() if d in days
            }
        else:
            new_colors = {
                d: c for d, c in colors.items() if d in days
            }
        self._detach_dates(days, keep_id=highlight_id)
        self.conn.execute(
            "UPDATE highlights SET label=?, color=?, dates=?, colors=?, "
            "updated=? WHERE id=?",
            (
                new_label,
                new_color,
                json.dumps([d.isoformat() for d in new_dates]),
                json.dumps({
                    d.isoformat(): c
                    for d, c in sorted(new_colors.items())
                }),
                datetime.now().isoformat(timespec="seconds"),
                highlight_id,
            ),
        )
        self.conn.commit()

    def set_day_color(self, highlight_id: int, d: date, color: str) -> None:
        """Задаёт цвет только для одного дня группы."""
        row = self.conn.execute(
            "SELECT * FROM highlights WHERE id = ?", (highlight_id,)
        ).fetchone()
        if row is None:
            return
        current = self._row_to_highlight(row)
        colors = dict(current.colors)
        if color.strip().lower() == current.color.strip().lower():
            colors.pop(d, None)
        else:
            colors[d] = color
        self.conn.execute(
            "UPDATE highlights SET colors=?, updated=? WHERE id=?",
            (
                json.dumps({
                    day.isoformat(): value
                    for day, value in sorted(colors.items())
                }),
                datetime.now().isoformat(timespec="seconds"),
                highlight_id,
            ),
        )
        self.conn.commit()

    def delete_highlight(self, highlight_id: int) -> None:
        self.conn.execute(
            "DELETE FROM highlights WHERE id = ?", (highlight_id,))
        self.conn.commit()

    def _detach_dates(self, days: set[date], keep_id: int | None) -> None:
        """Убирает указанные дни из чужих групп (пустые группы удаляются)."""
        if not days:
            return
        now = datetime.now().isoformat(timespec="seconds")
        for row in self.conn.execute("SELECT * FROM highlights").fetchall():
            if keep_id is not None and row["id"] == keep_id:
                continue
            highlight = self._row_to_highlight(row)
            remaining = [d for d in highlight.dates if d not in days]
            if len(remaining) == len(highlight.dates):
                continue
            if remaining:
                self.conn.execute(
                    "UPDATE highlights SET dates=?, updated=? WHERE id=?",
                    (
                        json.dumps([d.isoformat() for d in remaining]),
                        now,
                        row["id"],
                    ),
                )
            else:
                self.conn.execute(
                    "DELETE FROM highlights WHERE id=?", (row["id"],))
        self.conn.commit()

    def highlights_for_year(self, year: int) -> list[DayHighlight]:
        result: list[DayHighlight] = []
        for highlight in self.all_highlights():
            if any(d.year == year for d in highlight.dates):
                result.append(highlight)
        return result

    def highlight_map(self, year: int) -> dict[date, DayHighlight]:
        result: dict[date, DayHighlight] = {}
        for highlight in self.highlights_for_year(year):
            for d in highlight.dates:
                if d.year == year:
                    result[d] = highlight
        return result

    # ---------- напоминания ----------

    def add_reminder(self, d: date, at: time, text: str, repeat: str) -> int:
        if repeat not in VALID_REPEATS:
            raise ValueError(f"repeat must be one of {VALID_REPEATS}")
        cur = self.conn.execute(
            "INSERT INTO reminders(date, time, text, repeat, created) VALUES(?,?,?,?,?)",
            (
                d.isoformat(),
                at.strftime("%H:%M"),
                text.strip(),
                repeat,
                datetime.now().isoformat(timespec="seconds"),
            ),
        )
        self.conn.commit()
        return int(cur.lastrowid)

    def delete_reminder(self, reminder_id: int) -> None:
        self.conn.execute("DELETE FROM reminders WHERE id = ?", (reminder_id,))
        self.conn.commit()

    def _row_to_reminder(self, row: sqlite3.Row) -> Reminder:
        return Reminder(
            id=row["id"],
            anchor=date.fromisoformat(row["date"]),
            at=time.fromisoformat(row["time"]),
            text=row["text"],
            repeat=row["repeat"],
            last_fired=row["last_fired"],
            created=row["created"],
        )

    def all_reminders(self) -> list[Reminder]:
        rows = self.conn.execute("SELECT * FROM reminders ORDER BY date, time").fetchall()
        return [self._row_to_reminder(r) for r in rows]

    def reminders_for_year(self, year: int) -> dict[date, list[Reminder]]:
        result: dict[date, list[Reminder]] = {}
        for r in self.all_reminders():
            d = r.occurrence_in_year(year)
            if d is not None:
                result.setdefault(d, []).append(r)
        for items in result.values():
            items.sort(key=lambda r: r.at)
        return result

    def reminders_for_date(self, d: date) -> list[Reminder]:
        return self.reminders_for_year(d.year).get(d, [])

    def upcoming_reminders(self, limit: int = 200) -> list[tuple[datetime, Reminder]]:
        now = datetime.now()
        items: list[tuple[datetime, Reminder]] = []
        for r in self.all_reminders():
            items.append((r.next_occurrence(now), r))
        items.sort(key=lambda x: (x[0], x[1].text.lower()))
        return items[:limit]

    def due_reminders(self, now: datetime | None = None, grace_minutes: int = 90):
        """Напоминания, время которых наступило недавно и которые ещё не показаны."""
        now = now or datetime.now()
        grace = timedelta(minutes=grace_minutes)
        due: list[tuple[datetime, Reminder]] = []
        for r in self.all_reminders():
            occ = r.most_recent_occurrence(now)
            if not (occ <= now <= occ + grace):
                continue
            stamp = occ.strftime("%Y-%m-%d %H:%M")
            if r.last_fired == stamp:
                continue
            due.append((occ, r))
        due.sort(key=lambda x: x[0])
        return due

    def mark_fired(self, reminder_id: int, occurrence: datetime) -> None:
        self.conn.execute(
            "UPDATE reminders SET last_fired = ? WHERE id = ?",
            (occurrence.strftime("%Y-%m-%d %H:%M"), reminder_id),
        )
        self.conn.commit()

    # ---------- телефонная книга ----------

    def _row_to_contact(self, row: sqlite3.Row) -> Contact:
        try:
            phones = json.loads(row["phones"])
        except (ValueError, TypeError):
            phones = []
        try:
            emails = json.loads(row["emails"])
        except (ValueError, TypeError):
            emails = []
        return Contact(
            id=row["id"],
            name=row["name"],
            phones=[str(p) for p in phones if str(p).strip()],
            emails=[str(e) for e in emails if str(e).strip()],
            note=row["note"],
        )

    def all_contacts(self, search: str = "") -> list[Contact]:
        rows = self.conn.execute("SELECT * FROM contacts").fetchall()
        contacts = [self._row_to_contact(r) for r in rows]
        if search.strip():
            needle = search.strip().casefold()
            contacts = [
                c for c in contacts
                if needle in c.name.casefold()
                or needle in c.phone_text.casefold()
                or needle in c.email_text.casefold()
                or needle in c.note.casefold()
            ]
        contacts.sort(key=lambda c: (c.title.casefold(), c.phone_text))
        return contacts

    def contact_count(self) -> int:
        row = self.conn.execute("SELECT COUNT(*) AS n FROM contacts").fetchone()
        return int(row["n"]) if row else 0

    def add_contact(self, contact: Contact) -> int:
        cur = self.conn.execute(
            "INSERT INTO contacts(name, phones, emails, note, updated) "
            "VALUES(?,?,?,?,?)",
            (
                contact.name.strip(),
                json.dumps(contact.phones, ensure_ascii=False),
                json.dumps(contact.emails, ensure_ascii=False),
                contact.note.strip(),
                datetime.now().isoformat(timespec="seconds"),
            ),
        )
        self.conn.commit()
        return int(cur.lastrowid)

    def update_contact(self, contact: Contact) -> None:
        if contact.id is None:
            raise ValueError("contact.id is required")
        self.conn.execute(
            "UPDATE contacts SET name=?, phones=?, emails=?, note=?, updated=? "
            "WHERE id=?",
            (
                contact.name.strip(),
                json.dumps(contact.phones, ensure_ascii=False),
                json.dumps(contact.emails, ensure_ascii=False),
                contact.note.strip(),
                datetime.now().isoformat(timespec="seconds"),
                contact.id,
            ),
        )
        self.conn.commit()

    def delete_contact(self, contact_id: int) -> None:
        self.conn.execute("DELETE FROM contacts WHERE id=?", (contact_id,))
        self.conn.commit()

    # ---------- сессии программы ----------

    def close_stale_sessions(self) -> None:
        self.conn.execute(
            "UPDATE sessions SET ended=started, duration=0 WHERE ended IS NULL"
        )
        self.conn.commit()

    def start_session(self, started: datetime | None = None) -> int:
        started = started or datetime.now()
        cur = self.conn.execute(
            "INSERT INTO sessions(started, duration) VALUES(?, 0)",
            (started.isoformat(timespec="seconds"),),
        )
        self.conn.commit()
        return int(cur.lastrowid)

    def end_session(self, session_id: int, ended: datetime | None = None,
                    duration: int = 0) -> None:
        ended = ended or datetime.now()
        self.conn.execute(
            "UPDATE sessions SET ended=?, duration=? WHERE id=?",
            (ended.isoformat(timespec="seconds"), max(0, int(duration)), session_id),
        )
        self.conn.commit()

    def session_stats(self) -> dict:
        row = self.conn.execute(
            "SELECT COUNT(*) AS count, COALESCE(SUM(duration), 0) AS total, "
            "COALESCE(MAX(duration), 0) AS longest FROM sessions"
        ).fetchone()
        today = date.today().isoformat()
        today_row = self.conn.execute(
            "SELECT COUNT(*) AS n FROM sessions WHERE started >= ?",
            (today + "T00:00:00",),
        ).fetchone()
        count = int(row["count"]) if row else 0
        total = int(row["total"]) if row else 0
        return {
            "count": count,
            "total": total,
            "longest": int(row["longest"]) if row else 0,
            "average": int(round(total / count)) if count else 0,
            "today": int(today_row["n"]) if today_row else 0,
        }

    def recent_sessions(self, limit: int = 20) -> list[dict]:
        rows = self.conn.execute(
            "SELECT * FROM sessions ORDER BY id DESC LIMIT ?", (limit,)
        ).fetchall()
        result = []
        for row in rows:
            result.append({
                "id": row["id"],
                "started": datetime.fromisoformat(row["started"]),
                "ended": (datetime.fromisoformat(row["ended"])
                          if row["ended"] else None),
                "duration": int(row["duration"] or 0),
            })
        return result

    # ---------- настройки ----------

    def get_setting(self, key: str, default: str = "") -> str:
        row = self.conn.execute(
            "SELECT value FROM settings WHERE key = ?", (key,)
        ).fetchone()
        return row["value"] if row else default

    def set_setting(self, key: str, value: str) -> None:
        self.conn.execute(
            "INSERT INTO settings(key, value) VALUES(?,?) "
            "ON CONFLICT(key) DO UPDATE SET value=excluded.value",
            (key, value),
        )
        self.conn.commit()

    def close(self) -> None:
        self.conn.close()
