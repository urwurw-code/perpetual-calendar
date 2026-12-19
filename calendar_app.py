"""Вечный календарь: 12 месяцев любого года, заметки, напоминания и табель.

Запуск:  python calendar_app.py
"""

from __future__ import annotations

import csv
import os
import queue
import re
import subprocess
import sys
import time
import tkinter as tk
from datetime import date, datetime, time as dtime, timedelta
from pathlib import Path
from tkinter import colorchooser, filedialog, font as tkfont, messagebox, ttk

import autostart
from holidays_ru import (
    MONTHS_GEN,
    MONTHS_NOM,
    WEEKDAYS_FULL,
    WEEKDAYS_SHORT,
    day_info,
    fmt_date_ru,
    fmt_hours,
    month_days,
    month_grid,
    month_stats,
    year_has_official_data,
    year_stats,
)
from phonebook import Contact, load_vcards, save_vcards
from storage import DB_PATH, Database, DayHighlight, Reminder, data_dir
from system_stats import boot_time, uptime_seconds
from timetools import (
    TimeTools,
    TimerItem,
    fmt_clock,
    fmt_span,
    fmt_stopwatch,
    parse_duration,
)
from tray import TrayController
from window_state import (
    restore_geometry,
    save_geometry,
    track_geometry,
)

APP_TITLE = "Вечный календарь"
APP_VERSION = "2.5"

# ---------- палитра ----------
BG = "#eef2f8"
CARD = "#ffffff"
BORDER = "#dce3ee"
TEXT = "#111827"
MUTED = "#6b7280"
ACCENT = "#2563eb"
ACCENT_DARK = "#1d4ed8"
ACCENT_SOFT = "#dbeafe"
RED = "#c0392b"
RED_BG = "#fdecec"
WEEKEND_BG = "#f8fafc"
WORK_WEEKEND_BG = "#eaf3ff"
SHORT_BG = "#fff7e6"
SHORT = "#d97706"
NOTE = "#f59e0b"
REMINDER = "#0284c7"
GREEN = "#047857"

DEFAULT_STATUS = (
    "Наведите курсор на день — появится подсказка с информацией.  "
    "Клик по дню открывает заметку и напоминания.  "
    "Правый клик (или протяжка правой кнопкой) выделяет группу дней."
)

# ---------- цвета выделений ----------

HIGHLIGHT_COLORS: tuple[str, ...] = (
    "#fecaca", "#fca5a5", "#fed7aa", "#fdba74", "#fde68a", "#fcd34d",
    "#d9f99d", "#bef264", "#bbf7d0", "#86efac", "#a7f3d0", "#99f6e4",
    "#bae6fd", "#93c5fd", "#c7d2fe", "#ddd6fe", "#e9d5ff", "#f5d0fe",
    "#fbcfe8", "#f9a8d4",
)


def _hex_rgb(color: str) -> tuple[int, int, int] | None:
    value = color.strip().lstrip("#")
    if len(value) == 3:
        value = "".join(ch * 2 for ch in value)
    if len(value) != 6:
        return None
    try:
        return int(value[0:2], 16), int(value[2:4], 16), int(value[4:6], 16)
    except ValueError:
        return None


def contrast_color(color: str) -> str:
    """Тёмный или белый текст в зависимости от яркости фона."""
    rgb = _hex_rgb(color)
    if rgb is None:
        return TEXT
    r, g, b = rgb
    luminance = (0.299 * r + 0.587 * g + 0.114 * b) / 255
    return "#111827" if luminance > 0.58 else "#ffffff"


def shade_color(color: str, factor: float) -> str:
    """Затемняет или осветляет цвет (factor < 1 — темнее)."""
    rgb = _hex_rgb(color)
    if rgb is None:
        return color
    r, g, b = (max(0, min(255, int(round(ch * factor)))) for ch in rgb)
    return f"#{r:02x}{g:02x}{b:02x}"

# ---------- темы ----------

THEME_DEFAULTS: dict[str, str] = {
    "bg": "#eef2f8",
    "card": "#ffffff",
    "border": "#dce3ee",
    "text": "#111827",
    "muted": "#6b7280",
    "accent": "#2563eb",
    "accent_dark": "#1d4ed8",
    "accent_soft": "#dbeafe",
    "red": "#c0392b",
    "red_bg": "#fdecec",
    "weekend_bg": "#f8fafc",
    "work_weekend_bg": "#eaf3ff",
    "short_bg": "#fff7e6",
    "short": "#d97706",
    "note": "#f59e0b",
    "reminder": "#0284c7",
    "green": "#047857",
    "green_bg": "#ecfdf5",
    "weekend": "#9ca3af",
    "working_bg": "#f8fafc",
    "working_fg": "#4b5563",
    "off_bg": "#f3f4f6",
    "off_fg": "#4b5563",
    "card_shadow": "#e4e9f2",
    "accent_disabled": "#93c5fd",
    "disabled_fg": "#eef2f8",
    "ghost_active": "#f3f6fb",
    "ghost_pressed": "#e8eef8",
    "danger_bg": "#fff1f2",
    "danger_border": "#fecdd3",
    "danger_active": "#ffe4e6",
    "danger_pressed": "#fecdd3",
    "field_bg": "#ffffff",
    "heading_bg": "#f1f5fb",
    "heading_active": "#e8eef8",
    "scrollbar": "#cbd5e1",
    "today_white": "#ffffff",
    "weekend_number": "#b45353",
    "past_fg": "#9ca3af",
}

THEMES: dict[str, dict[str, str]] = {
    "light": {},
    "dark": {
        "bg": "#0f172a", "card": "#1e293b", "border": "#334155", "text": "#e2e8f0",
        "muted": "#94a3b8", "accent": "#3b82f6", "accent_dark": "#60a5fa",
        "accent_soft": "#1e3a8a", "red": "#f87171", "red_bg": "#4a1f1f",
        "weekend_bg": "#131c2e", "work_weekend_bg": "#22314e", "short_bg": "#3a2f14",
        "short": "#fbbf24", "note": "#fbbf24", "reminder": "#38bdf8",
        "green": "#34d399", "green_bg": "#0f2b22", "weekend": "#64748b",
        "working_bg": "#0f172a", "working_fg": "#b6bfcc", "off_bg": "#262b33",
        "off_fg": "#aeb9c8", "card_shadow": "#0b1120", "accent_disabled": "#1e3a8a",
        "disabled_fg": "#475569", "ghost_active": "#273449", "ghost_pressed": "#2f3d57",
        "danger_bg": "#3f1520", "danger_border": "#5e2030", "danger_active": "#4d1a26",
        "danger_pressed": "#6e2534", "field_bg": "#0f172a", "heading_bg": "#1e293b",
        "heading_active": "#3a4a63", "scrollbar": "#334155", "today_white": "#ffffff",
        "weekend_number": "#fca5a5", "past_fg": "#64748b",
    },
    "blue": {
        "bg": "#e8f0fb", "card": "#ffffff", "border": "#c9dcfb", "text": "#10233f",
        "muted": "#5b7290", "accent": "#1d4ed8", "accent_dark": "#1e40af",
        "accent_soft": "#dbeafe", "red": "#b3372c", "red_bg": "#fbe7e5",
        "weekend_bg": "#f2f6fc", "work_weekend_bg": "#e3edfb", "short_bg": "#fbf3de",
        "short": "#c77414", "note": "#d97706", "reminder": "#0369a1", "green": "#047857",
        "green_bg": "#e5f6ef", "weekend": "#8ea0b8", "working_bg": "#f2f6fc",
        "working_fg": "#51617a", "off_bg": "#eef2f6", "off_fg": "#4b5563",
        "card_shadow": "#d8e2f2", "accent_disabled": "#93c5fd", "disabled_fg": "#9aa8bd",
        "ghost_active": "#eef3fa", "ghost_pressed": "#e2eaf6", "danger_bg": "#fdeceb",
        "danger_border": "#f6cfca", "danger_active": "#fadfdc", "danger_pressed": "#f2c1bd",
        "field_bg": "#f7fbff", "heading_bg": "#e8f0fa", "heading_active": "#d3e0f2",
        "scrollbar": "#b9cbe4", "today_white": "#ffffff", "weekend_number": "#9a3423",
        "past_fg": "#8ea0b8",
    },
    "green": {
        "bg": "#e9f6ef", "card": "#ffffff", "border": "#cbe6d6", "text": "#123527",
        "muted": "#5f7a6b", "accent": "#047857", "accent_dark": "#036148",
        "accent_soft": "#d9f0e5", "red": "#b3372c", "red_bg": "#fbe7e5",
        "weekend_bg": "#f2f8f5", "work_weekend_bg": "#e2f2e8", "short_bg": "#faf5e3",
        "short": "#b07a10", "note": "#d97706", "reminder": "#0e7490", "green": "#047857",
        "green_bg": "#e5f6ef", "weekend": "#8ba394", "working_bg": "#f2f8f5",
        "working_fg": "#51705f", "off_bg": "#eef2f6", "off_fg": "#4b5563",
        "card_shadow": "#d8e8dd", "accent_disabled": "#93c5fd", "disabled_fg": "#9aa8bd",
        "ghost_active": "#edf5f0", "ghost_pressed": "#e0ebe3", "danger_bg": "#fdeceb",
        "danger_border": "#f6cfca", "danger_active": "#fadfdc", "danger_pressed": "#f2c1bd",
        "field_bg": "#f8fcf9", "heading_bg": "#e6f2ea", "heading_active": "#d2e5d9",
        "scrollbar": "#b3cfc0", "today_white": "#ffffff", "weekend_number": "#9a3423",
        "past_fg": "#8ba394",
    },
    "purple": {
        "bg": "#f1edfa", "card": "#ffffff", "border": "#ddd3ef", "text": "#241a3f",
        "muted": "#6f6391", "accent": "#6d28d9", "accent_dark": "#5b21b6",
        "accent_soft": "#ede9fe", "red": "#b3372c", "red_bg": "#fbe7e5",
        "weekend_bg": "#f7f5fc", "work_weekend_bg": "#efeafb", "short_bg": "#faf5e3",
        "short": "#b07a10", "note": "#c2410c", "reminder": "#6d28d9", "green": "#047857",
        "green_bg": "#e9f6ef", "weekend": "#9b92b8", "working_bg": "#f7f5fc",
        "working_fg": "#6a6285", "off_bg": "#eef2f6", "off_fg": "#4b5563",
        "card_shadow": "#e0d7ef", "accent_disabled": "#a78bfa", "disabled_fg": "#a79cc9",
        "ghost_active": "#f4f0fa", "ghost_pressed": "#e8e0f5", "danger_bg": "#fdeceb",
        "danger_border": "#eec9c2", "danger_active": "#f8d9d5", "danger_pressed": "#f0c3bc",
        "field_bg": "#faf8fe", "heading_bg": "#efeafb", "heading_active": "#e0d8f2",
        "scrollbar": "#c3b5de", "today_white": "#ffffff", "weekend_number": "#9a3423",
        "past_fg": "#9b92b8",
    },
    "orange": {
        "bg": "#fdf3e7", "card": "#ffffff", "border": "#f3ddc4", "text": "#40260e",
        "muted": "#857052", "accent": "#c2410c", "accent_dark": "#9a3412",
        "accent_soft": "#fdeedd", "red": "#c0392b", "red_bg": "#fdeceb",
        "weekend_bg": "#faf6f0", "work_weekend_bg": "#f8eede", "short_bg": "#fdf6dd",
        "short": "#b07a10", "note": "#d97706", "reminder": "#c2410c", "green": "#047857",
        "green_bg": "#e9f6ef", "weekend": "#b3a08c", "working_bg": "#faf6f0",
        "working_fg": "#75654f", "off_bg": "#f0f2f5", "off_fg": "#5b6470",
        "card_shadow": "#f0e2cf", "accent_disabled": "#f0a27c", "disabled_fg": "#c3b3a0",
        "ghost_active": "#f9f2e8", "ghost_pressed": "#f2e8da", "danger_bg": "#fdeceb",
        "danger_border": "#f0c3bc", "danger_active": "#f8d9d5", "danger_pressed": "#f0c3bc",
        "field_bg": "#fdf9f3", "heading_bg": "#f8f0e4", "heading_active": "#f0e4d0",
        "scrollbar": "#dcc6ac", "today_white": "#ffffff", "weekend_number": "#9a3423",
        "past_fg": "#b3a08c",
    },
    "teal": {
        "bg": "#e6f6f4", "card": "#ffffff", "border": "#c4e6e0", "text": "#0e3230",
        "muted": "#527a75", "accent": "#0f766e", "accent_dark": "#115e59",
        "accent_soft": "#d3f2ee", "red": "#b3372c", "red_bg": "#fdeceb",
        "weekend_bg": "#f2faf8", "work_weekend_bg": "#e0f5f1", "short_bg": "#fbf3de",
        "short": "#b07a10", "note": "#0e7490", "reminder": "#0f766e", "green": "#047857",
        "green_bg": "#e5f6ef", "weekend": "#84a8a2", "working_bg": "#f2faf8",
        "working_fg": "#527a75", "off_bg": "#eef4f3", "off_fg": "#55645f",
        "card_shadow": "#d2e8e3", "accent_disabled": "#5eead4", "disabled_fg": "#9dbfba",
        "ghost_active": "#ecf7f5", "ghost_pressed": "#dff0ec", "danger_bg": "#fdeceb",
        "danger_border": "#f0c3bc", "danger_active": "#f8d9d5", "danger_pressed": "#f0c3bc",
        "field_bg": "#f6fcfa", "heading_bg": "#e2f3ef", "heading_active": "#d0e8e2",
        "scrollbar": "#a9d4cc", "today_white": "#ffffff", "weekend_number": "#9a3423",
        "past_fg": "#84a8a2",
    },
    "pink": {
        "bg": "#fdeef5", "card": "#ffffff", "border": "#f6d3e2", "text": "#43152b",
        "muted": "#8a5a6e", "accent": "#be185d", "accent_dark": "#9d1449",
        "accent_soft": "#fce4ee", "red": "#c0392b", "red_bg": "#fde7ec",
        "weekend_bg": "#fbf2f7", "work_weekend_bg": "#f9e7f0", "short_bg": "#fbf3de",
        "short": "#b07a10", "note": "#c2410c", "reminder": "#be185d", "green": "#047857",
        "green_bg": "#e9f6ef", "weekend": "#c39cb2", "working_bg": "#fbf2f7",
        "working_fg": "#8a5f72", "off_bg": "#f6eef2", "off_fg": "#7a6070",
        "card_shadow": "#f2d8e4", "accent_disabled": "#f0a3c2", "disabled_fg": "#c9a3b4",
        "ghost_active": "#faf0f5", "ghost_pressed": "#f3e2ea", "danger_bg": "#fde7ec",
        "danger_border": "#f2c1cc", "danger_active": "#f9d9e2", "danger_pressed": "#f2c1cc",
        "field_bg": "#fdf6fa", "heading_bg": "#f8e9f2", "heading_active": "#f0d7e4",
        "scrollbar": "#d9b8ca", "today_white": "#ffffff", "weekend_number": "#9a3423",
        "past_fg": "#c39cb2",
    },
    "slate": {
        "bg": "#eef0f3", "card": "#ffffff", "border": "#d7dbe2", "text": "#20242b",
        "muted": "#6a7280", "accent": "#475569", "accent_dark": "#334155",
        "accent_soft": "#e2e8f0", "red": "#b3372c", "red_bg": "#fbe7e5",
        "weekend_bg": "#f6f7f9", "work_weekend_bg": "#eceff3", "short_bg": "#faf5e3",
        "short": "#b07a10", "note": "#b45309", "reminder": "#475569", "green": "#047857",
        "green_bg": "#e9f6ef", "weekend": "#9aa3af", "working_bg": "#f6f7f9",
        "working_fg": "#5b6472", "off_bg": "#f0f2f5", "off_fg": "#5b6470",
        "card_shadow": "#dfe3e8", "accent_disabled": "#94a3b8", "disabled_fg": "#a3aab6",
        "ghost_active": "#f3f5f8", "ghost_pressed": "#e8ebf0", "danger_bg": "#fdeceb",
        "danger_border": "#ecc6c0", "danger_active": "#f8d9d5", "danger_pressed": "#f0c3bc",
        "field_bg": "#f8fafc", "heading_bg": "#e9edf2", "heading_active": "#d9dfe7",
        "scrollbar": "#c3cad4", "today_white": "#ffffff", "weekend_number": "#9a3423",
        "past_fg": "#9aa3af",
    },
    "indigo": {
        "bg": "#ececfb", "card": "#ffffff", "border": "#d5d3f2", "text": "#1f1b3d",
        "muted": "#6c6690", "accent": "#4338ca", "accent_dark": "#3730a3",
        "accent_soft": "#e4e2fb", "red": "#b3372c", "red_bg": "#fbe7e5",
        "weekend_bg": "#f6f5fc", "work_weekend_bg": "#eceafb", "short_bg": "#faf5e3",
        "short": "#b07a10", "note": "#c2410c", "reminder": "#4338ca", "green": "#047857",
        "green_bg": "#e9f6ef", "weekend": "#a09ad0", "working_bg": "#f6f5fc",
        "working_fg": "#6a6698", "off_bg": "#efedf6", "off_fg": "#6a6688",
        "card_shadow": "#ddd8f0", "accent_disabled": "#a5b4fc", "disabled_fg": "#a79fc9",
        "ghost_active": "#f3f1fb", "ghost_pressed": "#e7e3f5", "danger_bg": "#fdeceb",
        "danger_border": "#ddc0bb", "danger_active": "#f2d3ce", "danger_pressed": "#eac6c0",
        "field_bg": "#f8f7fd", "heading_bg": "#eae8f9", "heading_active": "#d9d5ef",
        "scrollbar": "#c2bde8", "today_white": "#ffffff", "weekend_number": "#9a3423",
        "past_fg": "#a09ad0",
    },
    "pastel": {
        "bg": "#f7f9fc", "card": "#ffffff", "border": "#e2e8f2", "text": "#1e293b",
        "muted": "#71809a", "accent": "#2563eb", "accent_dark": "#1d4ed8",
        "accent_soft": "#dbeafe", "red": "#c0392b", "red_bg": "#fdecec",
        "weekend_bg": "#f8fafc", "work_weekend_bg": "#eaf3ff", "short_bg": "#fff7e6",
        "short": "#d97706", "note": "#f59e0b", "reminder": "#0284c7", "green": "#047857",
        "green_bg": "#ecfdf5", "weekend": "#b6c0cd", "working_bg": "#f8fafc",
        "working_fg": "#6b7787",
        "off_bg": "#f1f4f8", "off_fg": "#5d6875", "card_shadow": "#e8edf5",
        "accent_disabled": "#93c5fd", "disabled_fg": "#a8b4c4", "ghost_active": "#f3f6fb",
        "ghost_pressed": "#e8eef8", "danger_bg": "#fff1f2", "danger_border": "#fecdd3",
        "danger_active": "#ffe4e6", "danger_pressed": "#fecdd3", "field_bg": "#ffffff",
        "heading_bg": "#f1f5fb", "heading_active": "#e8eef8", "scrollbar": "#cbd5e1",
        "today_white": "#ffffff", "weekend_number": "#b45353", "past_fg": "#b6c0cd",
    },
    "forest": {
        "bg": "#e6f0e8", "card": "#ffffff", "border": "#cfdfcf", "text": "#1d2b1e",
        "muted": "#5f7a64", "accent": "#2f6b3f", "accent_dark": "#265732",
        "accent_soft": "#dfeedd", "red": "#b3372c", "red_bg": "#fbe7e5",
        "weekend_bg": "#f2f8f1", "work_weekend_bg": "#e3f2e2", "short_bg": "#faf5e3",
        "short": "#b07a10", "note": "#b45309", "reminder": "#2f6b3f", "green": "#047857",
        "green_bg": "#e5f6ef", "weekend": "#93ab8c", "working_bg": "#f2f8f1",
        "working_fg": "#4f6a52", "off_bg": "#eff2ec", "off_fg": "#5d6a5c",
        "card_shadow": "#d8e6d4", "accent_disabled": "#6fae82", "disabled_fg": "#9db3a0",
        "ghost_active": "#f0f7ee", "ghost_pressed": "#e2ecdf", "danger_bg": "#fdeceb",
        "danger_border": "#ecc6c0", "danger_active": "#f8d9d5", "danger_pressed": "#f0c3bc",
        "field_bg": "#f7faf4", "heading_bg": "#e6f2e2", "heading_active": "#d2e4cc",
        "scrollbar": "#b9cfa9", "today_white": "#ffffff", "weekend_number": "#9a3423",
        "past_fg": "#93ab8c",
    },
}

THEME_ORDER: list[str] = list(THEMES)


def theme_names() -> list[str]:
    """Список доступных тем."""
    return list(THEMES)


def theme_display(name: str) -> str:
    """Человекочитаемое название темы."""
    labels = {
        "light": "Светлая",
        "dark": "Тёмная",
        "blue": "Синяя",
        "green": "Зелёная",
        "purple": "Фиолетовая",
        "orange": "Оранжевая",
        "teal": "Бирюзовая",
        "pink": "Розовая",
        "slate": "Серая",
        "indigo": "Индиго",
        "pastel": "Пастельная",
        "forest": "Лесная",
    }
    return labels.get(name, "Светлая")


def set_active_theme(name: str) -> str:
    """Переключает цветовую тему и обновляет модульные константы."""
    theme = dict(THEME_DEFAULTS)
    theme.update(THEMES.get(name) or {})
    for key, value in theme.items():
        globals()[key.upper()] = value
    return name

DPI_SCALE = 1.0
USER_SCALE = 1.0
SCALE = 1.0


def px(value: float) -> int:
    return int(round(value * SCALE))


def fmt_dmy(d: date) -> str:
    return d.strftime("%d.%m.%Y")


def rounded_rect(canvas: tk.Canvas, x1, y1, x2, y2, r, **kwargs):
    r = max(0, r)
    points = [
        x1 + r, y1, x2 - r, y1, x2, y1, x2, y1 + r,
        x2, y2 - r, x2, y2, x2 - r, y2, x1 + r, y2,
        x1, y2, x1, y2 - r, x1, y1 + r, x1, y1,
    ]
    return canvas.create_polygon(
        points, smooth=True, splinesteps=16, **kwargs
    )


def choose_family(root: tk.Tk) -> str:
    families = set(tkfont.families(root))
    for name in ("Segoe UI", "Inter", "Arial", "DejaVu Sans", "Liberation Sans"):
        if name in families:
            return name
    return tkfont.nametofont("TkDefaultFont").actual("family")


def build_fonts(root: tk.Tk) -> dict[str, tuple]:
    f = choose_family(root)

    def size(value: int) -> int:
        return max(6, int(round(value * USER_SCALE)))

    return {
        "title": (f, size(19), "bold"),
        "subtitle": (f, size(9)),
        "year": (f, size(15), "bold"),
        "month": (f, size(11), "bold"),
        "weekday": (f, size(8), "bold"),
        "day": (f, size(9)),
        "day_bold": (f, size(9), "bold"),
        "tiny": (f, size(7)),
        "body": (f, size(9)),
        "body_bold": (f, size(9), "bold"),
        "big": (f, size(14), "bold"),
        "huge": (f, size(21), "bold"),
        "button": (f, size(9)),
        "mono": (f, size(9)),
    }


def open_path(path: str | Path) -> None:
    try:
        if sys.platform == "win32":
            os.startfile(str(path))  # type: ignore[attr-defined]
        elif sys.platform == "darwin":
            subprocess.Popen(["open", str(path)])
        else:
            subprocess.Popen(["xdg-open", str(path)])
    except Exception as exc:  # noqa: BLE001
        messagebox.showerror("Не удалось открыть", f"{path}\n\n{exc}")


def resource_path(name: str) -> Path:
    base = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent))
    return base / name


class MonthCard(tk.Canvas):
    """Карточка одного месяца, нарисованная на Canvas."""

    def __init__(self, parent, app: "CalendarApp", month: int):
        self.w = px(252)
        self.h = px(232)
        super().__init__(
            parent, width=self.w, height=self.h, bg=BG,
            highlightthickness=0, bd=0,
        )
        self.app = app
        self.month = month
        self.year = app.year
        self._hover: date | None = None
        self._grid: list[list] = []
        self._pad = px(10)
        self._grid_top = px(50)
        self._cell_h = px(27)
        self._cell_w = (self.w - 2 * self._pad) / 7
        self._label_font = tkfont.Font(font=self.app.f["tiny"])
        self.bind("<Button-1>", self._on_click)
        self.bind("<Motion>", self._on_motion)
        self.bind("<Leave>", self._on_leave)
        self.bind("<Button-3>", self._on_right_press)
        self.bind("<B3-Motion>", self._on_right_motion)
        self.bind("<ButtonRelease-3>", self._on_right_release)
        self.redraw()

    # ---------- рисование ----------

    def redraw(self) -> None:
        self.delete("all")
        w, h, pad = self.w, self.h, self._pad
        rounded_rect(self, px(2), px(3), w - px(1), h, px(12), fill=CARD_SHADOW, outline="")
        rounded_rect(self, 0, 0, w - px(2), h - px(3), px(12), fill=CARD, outline=BORDER, width=1)

        stats = month_stats(self.year, self.month)
        self.create_text(
            px(14), px(10), text=MONTHS_NOM[self.month - 1], anchor="nw",
            font=self.app.f["month"], fill=TEXT,
        )
        self.create_text(
            w - px(16), px(12),
            text=f"{stats.working_days} р.д. · {fmt_hours(stats.hours40)} ч",
            anchor="ne", font=self.app.f["tiny"], fill=MUTED,
        )

        self.create_line(px(14), px(28), w - px(16), px(28), fill=BG)
        for i, name in enumerate(WEEKDAYS_SHORT):
            cx = pad + self._cell_w * (i + 0.5)
            self.create_text(
                cx, px(39), text=name, anchor="center",
                font=self.app.f["weekday"],
                fill=RED if i >= 5 else MUTED,
            )

        self._grid = month_grid(self.year, self.month)
        for row, week in enumerate(self._grid):
            for col, info in enumerate(week):
                if info is None:
                    continue
                self._draw_day(row, col, info)

    def _draw_day(self, row: int, col: int, info) -> None:
        d = info.date
        x0 = self._pad + col * self._cell_w + px(1)
        y0 = self._grid_top + row * self._cell_h + px(1)
        x1 = x0 + self._cell_w - px(2)
        y1 = y0 + self._cell_h - px(2)
        cx = (x0 + x1) / 2
        cy = (y0 + y1) / 2

        highlight = self.app.highlights.get(d)
        highlight_color = (
            highlight.color_for(d) if highlight is not None else None)
        fill = None
        outline = ""
        if highlight_color is not None:
            fill = highlight_color
            outline = shade_color(highlight_color, 0.82)
        elif info.is_holiday or info.is_transfer:
            fill = RED_BG
        elif not info.is_working:
            fill = WEEKEND_BG
        elif info.is_weekend:
            fill = WORK_WEEKEND_BG
        elif info.shortened:
            fill = SHORT_BG

        if fill:
            rounded_rect(
                self, x0, y0, x1, y1, px(6), fill=fill,
                outline=outline, width=1 if outline else 0,
            )
        if d in self.app.right_selection:
            rounded_rect(
                self, x0, y0, x1, y1, px(6), fill="",
                outline=ACCENT, width=px(2),
            )
        elif self._hover == d:
            rounded_rect(
                self, x0, y0, x1, y1, px(6), fill="",
                outline=ACCENT, width=1,
            )

        is_today = d == date.today()
        if is_today:
            r = px(8)
            self.create_oval(
                cx - r, cy - px(4) - r, cx + r, cy - px(4) + r,
                fill=ACCENT, outline="",
            )
            number_color = TODAY_WHITE
            number_font = self.app.f["day_bold"]
        else:
            number_font = self.app.f["day_bold"] if info.is_holiday else self.app.f["day"]
            if highlight_color is not None:
                number_color = contrast_color(highlight_color)
            elif info.is_holiday or info.is_transfer:
                number_color = RED
            elif info.is_weekend and not info.is_working:
                number_color = WEEKEND_NUMBER
            elif info.is_weekend:
                number_color = ACCENT_DARK
            elif info.shortened:
                number_color = SHORT
            else:
                number_color = TEXT

        self.create_text(
            cx, cy - px(4), text=str(d.day), anchor="center",
            font=number_font, fill=number_color,
        )

        if info.shortened:
            r = px(1.8)
            sx = x1 - px(5)
            sy = y0 + px(4)
            self.create_oval(sx - r, sy - r, sx + r, sy + r, fill=SHORT, outline="")

        dots = []
        if self.app.notes.get(d):
            dots.append(NOTE)
        if self.app.reminders.get(d):
            dots.append(REMINDER)
        if dots:
            r = px(1.7)
            for i, color in enumerate(dots):
                x = x0 + px(4) + i * px(5)
                y = y0 + px(4)
                self.create_oval(x - r, y - r, x + r, y + r,
                                 fill=color, outline="")

        if highlight is not None and highlight.label:
            label = highlight.label.replace("\n", " ").strip()
            if label:
                self.create_text(
                    x0 + px(2), y1 - px(2), text=self._fit_label(label),
                    anchor="sw", font=self.app.f["tiny"],
                    fill=contrast_color(highlight_color or highlight.color),
                )

    def _fit_label(self, label: str) -> str:
        """Обрезает подпись по ширине ячейки, добавляя многоточие."""
        max_width = self._cell_w - px(5)
        if self._label_font.measure(label) <= max_width:
            return label
        while label and self._label_font.measure(label + "…") > max_width:
            label = label[:-1]
        return label.rstrip() + "…" if label.strip() else ""

    # ---------- события ----------

    def _cell_at(self, x: int, y: int):
        if y < self._grid_top or y >= self._grid_top + 6 * self._cell_h:
            return None
        col = int((x - self._pad) // self._cell_w)
        row = int((y - self._grid_top) // self._cell_h)
        if 0 <= row < 6 and 0 <= col < 7:
            return self._grid[row][col]
        return None

    def _on_click(self, event: tk.Event) -> None:
        info = self._cell_at(event.x, event.y)
        if info is not None:
            self.app.open_day(info.date)

    def _on_motion(self, event: tk.Event) -> None:
        info = self._cell_at(event.x, event.y)
        new_hover = info.date if info is not None else None
        if new_hover != self._hover:
            self._hover = new_hover
            self.configure(cursor="hand2" if new_hover else "")
            self.redraw()
            self.app.on_hover(info)
        x_root = getattr(event, "x_root", self.winfo_rootx() + event.x)
        y_root = getattr(event, "y_root", self.winfo_rooty() + event.y)
        self.app.update_day_tooltip(info, x_root, y_root)

    def _on_leave(self, _event: tk.Event) -> None:
        if self._hover is not None:
            self._hover = None
            self.configure(cursor="")
            self.redraw()
            self.app.on_hover(None)
        self.app.hide_day_tooltip()

    # ---------- выделение правой кнопкой ----------

    def _on_right_press(self, event: tk.Event):
        info = self._cell_at(event.x, event.y)
        if info is None:
            return "break"
        self.app.begin_right_selection(info.date)
        return "break"

    def _on_right_motion(self, event: tk.Event):
        if self.app.right_anchor is None:
            return "break"
        under = self.app.date_at_pointer()
        if under is not None:
            self.app.extend_right_selection(under)
        return "break"

    def _on_right_release(self, event: tk.Event):
        if self.app.right_anchor is None:
            return "break"
        dragged = self.app.right_dragged
        dates = sorted(self.app.right_selection)
        info = self._cell_at(event.x, event.y)
        self.app.finish_right_selection()

        if not dates:
            return "break"
        if not dragged and info is not None:
            existing = self.app.highlights.get(info.date)
            if existing is not None:
                self.app.open_highlight_dialog(
                    existing.dates, highlight=existing, active_date=info.date)
                return "break"
            self.app.open_highlight_dialog([info.date])
            return "break"
        self.app.open_highlight_dialog(dates)
        return "break"

    def set_year(self, year: int) -> None:
        self.year = year
        self._hover = None
        self.redraw()


class DayTooltip(tk.Toplevel):
    """Всплывающая подсказка с информацией о дне под курсором."""

    def __init__(self, app: "CalendarApp"):
        super().__init__(app.root)
        self.app = app
        self.overrideredirect(True)
        self.withdraw()
        try:
            self.attributes("-topmost", True)
        except tk.TclError:
            pass
        outer = tk.Frame(self, bg=BORDER)
        outer.pack(fill="both", expand=True)
        inner = tk.Frame(outer, bg=CARD)
        inner.pack(fill="both", expand=True, padx=1, pady=1)
        self.title_label = tk.Label(
            inner, text="", bg=CARD, fg=TEXT,
            font=self.app.f["body_bold"], anchor="w", justify="left",
        )
        self.title_label.pack(fill="x", padx=px(10), pady=(px(8), 0))
        self.body_label = tk.Label(
            inner, text="", bg=CARD, fg=TEXT,
            font=self.app.f["body"], anchor="w", justify="left",
            wraplength=px(310),
        )
        self.body_label.pack(fill="x", padx=px(10), pady=(px(3), 0))
        self.hint_label = tk.Label(
            inner, text="", bg=CARD, fg=MUTED,
            font=self.app.f["tiny"], anchor="w", justify="left",
        )
        self.hint_label.pack(fill="x", padx=px(10), pady=(px(6), px(8)))

    def show_at(self, lines: list[str], x_root: int, y_root: int) -> None:
        if not lines:
            return
        self.title_label.configure(text=lines[0])
        self.body_label.configure(text="\n".join(lines[1:-1]))
        self.hint_label.configure(text=lines[-1])
        self.update_idletasks()
        width = self.winfo_reqwidth()
        height = self.winfo_reqheight()
        screen_w = self.winfo_screenwidth()
        screen_h = self.winfo_screenheight()
        x = x_root + px(16)
        y = y_root + px(20)
        if x + width > screen_w - px(8):
            x = x_root - width - px(16)
        if y + height > screen_h - px(48):
            y = y_root - height - px(16)
        x = max(px(4), x)
        y = max(px(4), y)
        self.geometry(f"+{int(x)}+{int(y)}")
        self.deiconify()
        try:
            self.lift()
        except tk.TclError:
            pass

    def hide(self) -> None:
        try:
            self.withdraw()
        except tk.TclError:
            pass


def parse_time(text: str) -> dtime:
    value = text.strip().replace(".", ":").replace(",", ":")
    for fmt in ("%H:%M", "%H"):
        try:
            return datetime.strptime(value, fmt).time()
        except ValueError:
            pass
    raise ValueError(f"Неверное время: {text!r}")


class DayDialog(tk.Toplevel):
    """Окно заметки и напоминаний на выбранный день."""

    def __init__(self, app: "CalendarApp", d: date):
        super().__init__(app.root)
        self.app = app
        self.date = d
        self.info = day_info(d)
        self.original_note = app.db.get_note(d)
        self.title(f"День — {fmt_date_ru(d)}")
        self.configure(bg=BG)
        self.transient(app.root)
        self.resizable(True, True)
        self.minsize(px(500), px(560))
        restored = restore_geometry(
            self, app.db, "day", px(570), px(660), px(500), px(560))
        self._build()
        self._refresh_reminders()
        if not restored:
            self._center()
        track_geometry(self, app.db, "day")
        self.protocol("WM_DELETE_WINDOW", self._on_close)
        self.bind("<Escape>", lambda _e: self._on_close())
        self.bind("<Control-s>", lambda _e: self._save())
        self.after(60, self._grab)

    def _grab(self) -> None:
        try:
            self.grab_set()
            self.note_text.focus_set()
        except tk.TclError:
            pass

    def _center(self) -> None:
        self.update_idletasks()
        w, h = self.winfo_width(), self.winfo_height()
        sw, sh = self.winfo_screenwidth(), self.winfo_screenheight()
        x = self.app.root.winfo_rootx() + (self.app.root.winfo_width() - w) // 2
        y = self.app.root.winfo_rooty() + (self.app.root.winfo_height() - h) // 2
        x = max(10, min(x, sw - w - 10))
        y = max(10, min(y, sh - h - 40))
        self.geometry(f"+{x}+{y}")

    # ---------- интерфейс ----------

    def _build(self) -> None:
        header = tk.Frame(self, bg=CARD)
        header.pack(side="top", fill="x")
        inner = tk.Frame(header, bg=CARD)
        inner.pack(fill="x", padx=px(20), pady=px(14))

        left = tk.Frame(inner, bg=CARD)
        left.pack(side="left", fill="x", expand=True)
        title = f"{self.date.day} {MONTHS_GEN[self.date.month - 1]} {self.date.year}"
        tk.Label(
            left, text=title, bg=CARD, fg=TEXT, font=self.app.f["huge"],
            anchor="w",
        ).pack(anchor="w")
        wd = WEEKDAYS_FULL[self.date.weekday()].capitalize()
        if self.date == date.today():
            wd = "сегодня · " + wd
        tk.Label(
            left, text=wd, bg=CARD, fg=MUTED, font=self.app.f["body"],
            anchor="w",
        ).pack(anchor="w", pady=(px(2), 0))

        right = tk.Frame(inner, bg=CARD)
        right.pack(side="right", anchor="e")
        bg, fg = self._badge_colors()
        tk.Label(
            right, text=self.info.status_text, bg=bg, fg=fg,
            font=self.app.f["body_bold"], padx=px(10), pady=px(4),
        ).pack(anchor="e")
        tk.Label(
            right, text=f"{fmt_hours(self.info.hours)} ч", bg=CARD, fg=MUTED,
            font=self.app.f["body"], anchor="e",
        ).pack(anchor="e", pady=(px(4), 0))

        tk.Frame(self, bg=BORDER, height=1).pack(side="top", fill="x")

        footer = tk.Frame(self, bg=CARD)
        footer.pack(side="bottom", fill="x")
        tk.Frame(footer, bg=BORDER, height=1).pack(side="top", fill="x")
        fbtn = tk.Frame(footer, bg=CARD)
        fbtn.pack(fill="x", padx=px(20), pady=px(12))
        ttk.Button(
            fbtn, text="Сохранить", style="Accent.TButton", command=self._save,
        ).pack(side="right")
        ttk.Button(
            fbtn, text="Закрыть", style="Ghost.TButton", command=self._on_close,
        ).pack(side="right", padx=(0, px(8)))
        ttk.Button(
            fbtn, text="Очистить поле", style="Ghost.TButton",
            command=self._clear_note,
        ).pack(side="left")

        body = tk.Frame(self, bg=BG)
        body.pack(side="top", fill="both", expand=True)
        wrap = tk.Frame(body, bg=BG)
        wrap.pack(fill="both", expand=True, padx=px(20), pady=px(12))

        row = tk.Frame(wrap, bg=BG)
        row.pack(fill="x")
        tk.Label(
            row, text="Пометка", bg=BG, fg=TEXT,
            font=self.app.f["body_bold"],
        ).pack(side="left")
        tk.Label(
            row, text="любой текст: дела, дни рождения, комментарии",
            bg=BG, fg=MUTED, font=self.app.f["tiny"],
        ).pack(side="left", padx=(px(8), 0))

        text_box = tk.Frame(wrap, bg=CARD, highlightthickness=1,
                            highlightbackground=BORDER, highlightcolor=ACCENT)
        text_box.pack(fill="x", pady=(px(6), 0))
        self.note_text = tk.Text(
            text_box, height=5, wrap="word", font=self.app.f["body"],
            bg=CARD, fg=TEXT, relief="flat", bd=0, padx=px(8), pady=px(6),
            insertbackground=TEXT, undo=True,
        )
        note_sb = ttk.Scrollbar(text_box, orient="vertical",
                                command=self.note_text.yview)
        note_sb.pack(side="right", fill="y")
        self.note_text.configure(yscrollcommand=note_sb.set)
        self.note_text.pack(side="left", fill="both", expand=True)
        self.note_text.insert("1.0", self.original_note)

        tk.Frame(wrap, bg=BORDER, height=1).pack(fill="x", pady=px(12))

        rem_head = tk.Frame(wrap, bg=BG)
        rem_head.pack(fill="x")
        tk.Label(
            rem_head, text="Напоминания", bg=BG, fg=TEXT,
            font=self.app.f["body_bold"],
        ).pack(side="left")
        self.rem_count = tk.StringVar(value="0")
        tk.Label(
            rem_head, textvariable=self.rem_count, bg=ACCENT_SOFT, fg=ACCENT_DARK,
            font=self.app.f["tiny"], padx=px(6), pady=px(1),
        ).pack(side="left", padx=(px(6), 0))

        tree_box = tk.Frame(wrap, bg=CARD)
        tree_box.pack(fill="x", pady=(px(6), 0))
        self.rem_tree = ttk.Treeview(
            tree_box, columns=("time", "repeat", "text"), show="headings",
            height=4, selectmode="browse",
        )
        self.rem_tree.heading("time", text="Время")
        self.rem_tree.heading("repeat", text="Повтор")
        self.rem_tree.heading("text", text="Текст")
        self.rem_tree.column("time", width=px(66), minwidth=px(50), anchor="center")
        self.rem_tree.column("repeat", width=px(100), minwidth=px(80), anchor="center")
        self.rem_tree.column("text", width=px(330), minwidth=px(150), anchor="w")
        self.rem_tree.tag_configure("yearly", foreground=ACCENT_DARK)
        self.rem_tree.tag_configure("monthly", foreground=ACCENT_DARK)
        self.rem_tree.tag_configure("weekly", foreground=ACCENT_DARK)
        self.rem_tree.tag_configure("past", foreground=PAST_FG)
        rem_sb = ttk.Scrollbar(tree_box, orient="vertical",
                               command=self.rem_tree.yview)
        rem_sb.pack(side="right", fill="y")
        self.rem_tree.configure(yscrollcommand=rem_sb.set)
        self.rem_tree.pack(side="left", fill="both", expand=True)
        self.rem_tree.bind("<Delete>", lambda _e: self._delete_selected())

        del_row = tk.Frame(wrap, bg=BG)
        del_row.pack(fill="x", pady=(px(4), 0))
        ttk.Button(
            del_row, text="Удалить выбранное", style="Ghost.TButton",
            command=self._delete_selected,
        ).pack(side="left")

        tk.Frame(wrap, bg=BORDER, height=1).pack(fill="x", pady=px(12))

        tk.Label(
            wrap, text="Новое напоминание", bg=BG, fg=TEXT,
            font=self.app.f["body_bold"],
        ).pack(anchor="w")

        form = tk.Frame(wrap, bg=BG)
        form.pack(fill="x", pady=(px(6), 0))
        tk.Label(form, text="Время", bg=BG, fg=MUTED,
                 font=self.app.f["tiny"]).pack(side="left")
        self.time_var = tk.StringVar(value="09:00")
        ttk.Entry(form, textvariable=self.time_var, width=7,
                  justify="center", font=self.app.f["body"]).pack(
            side="left", padx=(px(4), px(14)))
        tk.Label(form, text="Повтор", bg=BG, fg=MUTED,
                 font=self.app.f["tiny"]).pack(side="left")
        self.repeat_var = tk.StringVar(value="Один раз")
        ttk.Combobox(
            form, textvariable=self.repeat_var, state="readonly",
            values=("Один раз", "Каждый год", "Каждый месяц", "Каждую неделю"),
            width=14,
            font=self.app.f["body"],
        ).pack(side="left", padx=(px(4), 0))

        self.rem_text_var = tk.StringVar()
        self.rem_entry = ttk.Entry(wrap, textvariable=self.rem_text_var,
                                   font=self.app.f["body"])
        self.rem_entry.pack(fill="x", pady=(px(6), 0))
        self.rem_entry.bind("<Return>", lambda _e: self._add_reminder())

        add_row = tk.Frame(wrap, bg=BG)
        add_row.pack(fill="x", pady=(px(6), 0))
        hint = {
            "Один раз": "Разовое напоминание — сработает в назначенный день",
            "Каждый год": "«Каждый год» — повтор в эту же дату ежегодно",
            "Каждый месяц": "«Каждый месяц» — повтор в тот же день месяца",
            "Каждую неделю": "«Каждую неделю» — повтор каждую неделю",
        }.get(self.repeat_var.get(), "«Каждый год» — повтор в эту же дату ежегодно")
        if (self.repeat_var.get() == "Каждый год"
                and self.date.month == 2 and self.date.day == 29):
            hint = "29 февраля в невисокосные годы сработает 28 февраля"
        tk.Label(add_row, text=hint, bg=BG, fg=MUTED,
                 font=self.app.f["tiny"]).pack(side="left")
        ttk.Button(
            add_row, text="Добавить", style="Accent.TButton",
            command=self._add_reminder,
        ).pack(side="right")

    def _badge_colors(self) -> tuple[str, str]:
        info = self.info
        if info.is_holiday or info.is_transfer:
            return RED_BG, RED
        if not info.is_working:
            return OFF_BG, OFF_FG
        if info.is_weekend:
            return WORK_WEEKEND_BG, ACCENT_DARK
        if info.shortened:
            return SHORT_BG, SHORT
        return GREEN_BG, GREEN

    # ---------- напоминания ----------

    def _refresh_reminders(self) -> None:
        for iid in self.rem_tree.get_children():
            self.rem_tree.delete(iid)
        items = self.app.db.reminders_for_date(self.date)
        for r in items:
            tag = r.repeat if r.repeat != "once" else None
            self.rem_tree.insert(
                "", "end", iid=str(r.id),
                values=(
                    r.at.strftime("%H:%M"),
                    r.repeat_text(),
                    r.text.replace("\n", " "),
                ),
                tags=(tag,) if tag else (),
            )
        self.rem_count.set(str(len(items)))

    def _add_reminder(self) -> bool:
        text = self.rem_text_var.get().strip()
        if not text:
            messagebox.showwarning(
                "Напоминание", "Введите текст напоминания.", parent=self)
            self.rem_entry.focus_set()
            return False
        try:
            at = parse_time(self.time_var.get())
        except ValueError:
            messagebox.showerror(
                "Напоминание", "Введите время в формате ЧЧ:ММ, например 09:30.",
                parent=self)
            return False
        repeat_value = self.repeat_var.get()
        repeat = {
            "Один раз": "once",
            "Каждый год": "yearly",
            "Каждый месяц": "monthly",
            "Каждую неделю": "weekly",
        }.get(repeat_value, "once")
        self.app.db.add_reminder(self.date, at, text, repeat)
        self.rem_text_var.set("")
        self._refresh_reminders()
        self.app.refresh_data()
        self.app.flash_status(
            f"Напоминание добавлено: {fmt_date_ru(self.date)} в {at.strftime('%H:%M')}")
        self.rem_entry.focus_set()
        return True

    def _delete_selected(self) -> None:
        sel = self.rem_tree.selection()
        if not sel:
            messagebox.showinfo(
                "Напоминания", "Сначала выберите напоминание в таблице.",
                parent=self)
            return
        values = self.rem_tree.item(sel[0], "values")
        if not messagebox.askyesno(
            "Удалить напоминание",
            f"Удалить напоминание «{values[2]}»?",
            parent=self,
        ):
            return
        self.app.db.delete_reminder(int(sel[0]))
        self._refresh_reminders()
        self.app.refresh_data()
        self.app.flash_status("Напоминание удалено")

    # ---------- заметка ----------

    def _current_note(self) -> str:
        return self.note_text.get("1.0", "end-1c").strip()

    def _is_dirty(self) -> bool:
        return self._current_note() != self.original_note

    def _save(self) -> bool:
        text = self._current_note()
        self.app.db.set_note(self.date, text)
        self.original_note = text
        self.app.refresh_data()
        if self.rem_text_var.get().strip() and not self._add_reminder():
            return False
        self.app.flash_status(f"Сохранено: {fmt_date_ru(self.date)}")
        self._destroy()
        return True

    def _clear_note(self) -> None:
        self.note_text.delete("1.0", "end")
        self.note_text.focus_set()

    def _on_close(self) -> None:
        if self._is_dirty():
            answer = messagebox.askyesnocancel(
                "Не сохранено", "Сохранить изменения пометки?", parent=self)
            if answer is None:
                return
            if answer:
                self._save()
                return
        self._destroy()

    def _destroy(self) -> None:
        save_geometry(self, self.app.db, "day")
        try:
            self.grab_release()
        except tk.TclError:
            pass
        self.app.day_dialog = None
        self.destroy()
        self.app._schedule_next_popup(200)


class HighlightDialog(tk.Toplevel):
    """Диалог выделения группы дней: текстовая пометка и цвет."""

    def __init__(self, app: "CalendarApp", dates, highlight=None,
                 active_date=None):
        super().__init__(app.root)
        self.app = app
        self.dates = sorted(set(dates))
        self.highlight = highlight
        self.active_date = (
            active_date if active_date in self.dates else None)
        if highlight is not None and self.active_date is not None:
            self.color = highlight.color_for(self.active_date)
        elif highlight is not None:
            self.color = highlight.color
        else:
            self.color = HIGHLIGHT_COLORS[12]
        self.label_var = tk.StringVar(
            value=highlight.label if highlight is not None else "")
        self.scope_var = tk.StringVar(
            value="day" if self.active_date is not None else "group")
        self.title("Изменить выделение" if highlight is not None else "Выделить дни")
        self.configure(bg=BG)
        self.transient(app.root)
        self.resizable(False, False)
        self._swatches: list[tk.Frame] = []
        self._build()
        self.protocol("WM_DELETE_WINDOW", self._close)
        self.bind("<Return>", lambda _e: self._save())
        self.bind("<Escape>", lambda _e: self._close())
        self.update_idletasks()
        self._center()
        try:
            self.grab_set()
        except tk.TclError:
            pass
        self.label_entry.focus_set()

    def _range_text(self) -> str:
        if not self.dates:
            return ""
        first, last = self.dates[0], self.dates[-1]
        if first == last:
            return fmt_date_ru(first, with_weekday=True)
        return f"{fmt_date_ru(first)} — {fmt_date_ru(last)}"

    def _center(self) -> None:
        root = self.app.root
        x = root.winfo_rootx() + max(0, (root.winfo_width() - self.winfo_width()) // 2)
        y = root.winfo_rooty() + max(0, (root.winfo_height() - self.winfo_height()) // 2)
        self.geometry(f"+{int(x)}+{int(y)}")

    def _build(self) -> None:
        outer = tk.Frame(self, bg=BG)
        outer.pack(fill="both", expand=True, padx=px(14), pady=px(14))
        card = tk.Frame(outer, bg=CARD, highlightbackground=BORDER,
                        highlightthickness=1)
        card.pack(fill="both", expand=True)

        tk.Label(
            card, text="Выделение дней", bg=CARD, fg=TEXT,
            font=self.app.f["body_bold"],
        ).pack(anchor="w", padx=px(14), pady=(px(12), px(2)))
        tk.Label(
            card, text=self._range_text(), bg=CARD, fg=MUTED,
            font=self.app.f["tiny"],
        ).pack(anchor="w", padx=px(14))
        tk.Label(
            card, text=f"Дней в группе: {len(self.dates)}", bg=CARD, fg=MUTED,
            font=self.app.f["tiny"],
        ).pack(anchor="w", padx=px(14), pady=(0, px(10)))

        tk.Label(
            card, text="Текстовая пометка", bg=CARD, fg=TEXT,
            font=self.app.f["body_bold"],
        ).pack(anchor="w", padx=px(14))
        self.label_entry = ttk.Entry(
            card, textvariable=self.label_var, font=self.app.f["body"])
        self.label_entry.pack(fill="x", padx=px(14), pady=(px(4), px(2)))
        tk.Label(
            card, text="Пометка общая для всех дней группы. "
                       "Например: отпуск, командировка, дежурство.",
            bg=CARD, fg=MUTED, font=self.app.f["tiny"],
        ).pack(anchor="w", padx=px(14), pady=(0, px(10)))

        tk.Label(
            card, text="Цвет ячеек", bg=CARD, fg=TEXT,
            font=self.app.f["body_bold"],
        ).pack(anchor="w", padx=px(14))
        if self._can_scope():
            scope_row = tk.Frame(card, bg=CARD)
            scope_row.pack(anchor="w", padx=px(10), pady=(px(2), 0))
            for value, text in (
                ("day", "Только этот день"),
                ("group", f"Вся группа ({len(self.dates)} дн.)"),
            ):
                tk.Radiobutton(
                    scope_row, text=text, value=value,
                    variable=self.scope_var, command=self._scope_changed,
                    bg=CARD, fg=TEXT, activebackground=CARD,
                    activeforeground=TEXT, selectcolor=ACCENT_SOFT,
                    font=self.app.f["body"], anchor="w",
                ).pack(side="left", padx=(0, px(12)))
            self.scope_hint = tk.Label(
                card, text="", bg=CARD, fg=MUTED,
                font=self.app.f["tiny"],
            )
            self.scope_hint.pack(anchor="w", padx=px(14), pady=(0, px(2)))
            self._scope_changed()
        swatch_box = tk.Frame(card, bg=CARD)
        swatch_box.pack(anchor="w", padx=px(12), pady=(px(6), px(4)))
        for i, color in enumerate(HIGHLIGHT_COLORS):
            swatch = tk.Frame(
                swatch_box, bg=color, width=px(26), height=px(26),
                cursor="hand2", highlightthickness=1,
                highlightbackground=BORDER,
            )
            swatch.grid(row=i // 10, column=i % 10, padx=px(3), pady=px(3))
            swatch.pack_propagate(False)
            swatch.bind("<Button-1>", lambda _e, c=color: self._pick_color(c))
            self._swatches.append(swatch)

        color_row = tk.Frame(card, bg=CARD)
        color_row.pack(fill="x", padx=px(14), pady=(px(2), px(10)))
        self.preview = tk.Label(
            color_row, text="Пример", bg=self.color,
            fg=contrast_color(self.color), font=self.app.f["tiny"],
            padx=px(8), pady=px(3),
        )
        self.preview.pack(side="left")
        ttk.Button(
            color_row, text="Другой цвет…", style="Ghost.TButton",
            command=self._custom_color,
        ).pack(side="left", padx=(px(8), 0))

        buttons = tk.Frame(card, bg=CARD)
        buttons.pack(fill="x", padx=px(14), pady=(0, px(12)))
        ttk.Button(
            buttons, text="Отмена", style="Ghost.TButton", command=self._close,
        ).pack(side="right")
        ttk.Button(
            buttons, text="Сохранить", style="Accent.TButton", command=self._save,
        ).pack(side="right", padx=(0, px(8)))
        if self.highlight is not None:
            ttk.Button(
                buttons, text="Снять выделение", style="Danger.TButton",
                command=self._delete,
            ).pack(side="left")

        self._refresh_swatches()

    def _can_scope(self) -> bool:
        """Можно ли выбрать цвет отдельного дня или всей группы."""
        return (self.highlight is not None
                and self.active_date is not None
                and len(self.dates) > 1)

    def _scope_changed(self) -> None:
        if not hasattr(self, "scope_hint"):
            return
        if (self.scope_var.get() == "day"
                and self.active_date is not None):
            text = f"Цвет изменится только для {fmt_date_ru(self.active_date, with_weekday=True)}"
            if self.highlight is not None and self.highlight.has_own_color(self.active_date):
                text += " (у дня уже свой цвет)"
            self.scope_hint.configure(text=text + ".")
        else:
            self.scope_hint.configure(
                text=f"Цвет изменится для всех дней группы "
                     f"({len(self.dates)} шт.).")

    def _pick_color(self, color: str) -> None:
        self.color = color
        self._refresh_swatches()

    def _refresh_swatches(self) -> None:
        for swatch, color in zip(self._swatches, HIGHLIGHT_COLORS):
            selected = color.lower() == self.color.lower()
            swatch.configure(
                highlightthickness=px(2) if selected else 1,
                highlightbackground=ACCENT if selected else BORDER,
            )
        if hasattr(self, "preview"):
            self.preview.configure(
                bg=self.color, fg=contrast_color(self.color))

    def _custom_color(self) -> None:
        result = colorchooser.askcolor(
            color=self.color, parent=self, title="Цвет выделения")
        if result and result[1]:
            self.color = result[1]
            self._refresh_swatches()

    def _save(self) -> None:
        if not self.dates:
            return
        label = " ".join(self.label_var.get().split())
        day_only = (
            self.highlight is not None
            and self.active_date is not None
            and self.scope_var.get() == "day"
            and len(self.dates) > 1
        )
        if self.highlight is None:
            self.app.db.add_highlight(label, self.color, self.dates)
            message = "Дни выделены"
            detail = self._range_text()
        elif day_only:
            self.app.db.update_highlight(self.highlight.id, label=label)
            self.app.db.set_day_color(
                self.highlight.id, self.active_date, self.color)
            message = "Цвет дня изменён"
            detail = fmt_date_ru(self.active_date)
        else:
            self.app.db.update_highlight(
                self.highlight.id, label=label, color=self.color,
                apply_color_to_all=True,
            )
            message = "Выделение изменено"
            detail = self._range_text()
        self._close()
        self.app.refresh_data()
        self.app.flash_status(f"{message}: {detail}")

    def _delete(self) -> None:
        if self.highlight is None:
            self._close()
            return
        if not messagebox.askyesno(
            "Снять выделение",
            f"Снять выделение с группы дней ({len(self.dates)} шт.)?",
            parent=self,
        ):
            return
        self.app.db.delete_highlight(self.highlight.id)
        self._close()
        self.app.refresh_data()
        self.app.flash_status("Выделение снято")

    def _close(self) -> None:
        try:
            self.grab_release()
        except tk.TclError:
            pass
        self.destroy()


class RemindersWindow(tk.Toplevel):
    """Список всех напоминаний."""

    def __init__(self, app: "CalendarApp"):
        super().__init__(app.root)
        self.app = app
        self.title("Напоминания")
        self.configure(bg=BG)
        self.transient(app.root)
        self.minsize(px(680), px(420))
        restore_geometry(self, app.db, "reminders", px(860), px(540), px(680), px(420))
        track_geometry(self, app.db, "reminders")
        self._build()
        self.refresh()
        self.protocol("WM_DELETE_WINDOW", self._close)

    def _build(self) -> None:
        header = tk.Frame(self, bg=CARD)
        header.pack(side="top", fill="x")
        inner = tk.Frame(header, bg=CARD)
        inner.pack(fill="x", padx=px(20), pady=px(14))
        tk.Label(
            inner, text="Напоминания", bg=CARD, fg=TEXT,
            font=self.app.f["title"], anchor="w",
        ).pack(side="left")
        self.count_label = tk.Label(
            inner, text="", bg=CARD, fg=MUTED, font=self.app.f["body"],
        )
        self.count_label.pack(side="right")
        tk.Label(
            inner, text="  однократные и повторяющиеся", bg=CARD, fg=MUTED,
            font=self.app.f["body"],
        ).pack(side="left", padx=(px(8), 0), pady=(px(6), 0))
        tk.Frame(self, bg=BORDER, height=1).pack(side="top", fill="x")

        footer = tk.Frame(self, bg=CARD)
        footer.pack(side="bottom", fill="x")
        tk.Frame(footer, bg=BORDER, height=1).pack(side="top", fill="x")
        fbtn = tk.Frame(footer, bg=CARD)
        fbtn.pack(fill="x", padx=px(20), pady=px(10))
        ttk.Button(
            fbtn, text="Закрыть", style="Ghost.TButton", command=self._close,
        ).pack(side="right")
        ttk.Button(
            fbtn, text="Обновить", style="Ghost.TButton", command=self.refresh,
        ).pack(side="right", padx=(0, px(8)))
        ttk.Button(
            fbtn, text="Удалить", style="Danger.TButton",
            command=self._delete_selected,
        ).pack(side="left")
        ttk.Button(
            fbtn, text="Открыть день", style="Accent.TButton",
            command=self._open_selected,
        ).pack(side="left", padx=(px(8), 0))

        body = tk.Frame(self, bg=BG)
        body.pack(fill="both", expand=True, padx=px(16), pady=px(12))
        box = tk.Frame(body, bg=CARD)
        box.pack(fill="both", expand=True)
        self.tree = ttk.Treeview(
            box, columns=("next", "time", "repeat", "text"),
            show="headings", selectmode="browse",
        )
        for col, title, width, anchor in (
            ("next", "Когда", 145, "center"),
            ("time", "Время", 70, "center"),
            ("repeat", "Повтор", 100, "center"),
            ("text", "Текст", 420, "w"),
        ):
            self.tree.heading(col, text=title)
            self.tree.column(col, width=px(width), minwidth=px(50), anchor=anchor)
        self.tree.tag_configure("past", foreground=PAST_FG)
        self.tree.tag_configure("yearly", foreground=ACCENT_DARK)
        self.tree.tag_configure("monthly", foreground=ACCENT_DARK)
        self.tree.tag_configure("weekly", foreground=ACCENT_DARK)
        sb = ttk.Scrollbar(box, orient="vertical", command=self.tree.yview)
        sb.pack(side="right", fill="y")
        self.tree.configure(yscrollcommand=sb.set)
        self.tree.pack(side="left", fill="both", expand=True)
        self.tree.bind("<Double-1>", lambda _e: self._open_selected())

    def refresh(self) -> None:
        for iid in self.tree.get_children():
            self.tree.delete(iid)
        now = datetime.now()
        items: list[tuple[datetime, Reminder]] = []
        for r in self.app.db.all_reminders():
            occ = r.next_occurrence(now)
            items.append((occ, r))
        items.sort(key=lambda x: (x[0] < now, x[0], x[1].text.lower()))
        for occ, r in items:
            is_past = occ < now and r.is_once
            tags = ["past"] if is_past else ([r.repeat] if not r.is_once else [])
            self.tree.insert(
                "", "end", iid=str(r.id),
                values=(
                    occ.strftime("%d.%m.%Y, ") + WEEKDAYS_SHORT[occ.weekday()],
                    r.at.strftime("%H:%M"),
                    r.repeat_text(),
                    r.text.replace("\n", " "),
                ),
                tags=tags,
            )
        self.count_label.configure(text=f"Всего: {len(items)}")

    def _selected_reminder(self) -> Reminder | None:
        sel = self.tree.selection()
        if not sel:
            return None
        for r in self.app.db.all_reminders():
            if r.id == int(sel[0]):
                return r
        return None

    def _open_selected(self) -> None:
        r = self._selected_reminder()
        if r is None:
            messagebox.showinfo("Напоминания", "Выберите строку в таблице.", parent=self)
            return
        d = r.occurrence_in_year(self.app.year) or r.anchor
        self.app.open_day(d)

    def _delete_selected(self) -> None:
        r = self._selected_reminder()
        if r is None:
            messagebox.showinfo("Напоминания", "Выберите строку в таблице.", parent=self)
            return
        if not messagebox.askyesno(
            "Удалить напоминание",
            f"Удалить напоминание «{r.text}»?",
            parent=self,
        ):
            return
        self.app.db.delete_reminder(r.id)
        self.app.refresh_data()
        self.refresh()

    def _close(self) -> None:
        save_geometry(self, self.app.db, "reminders")
        self.app.reminders_window = None
        self.destroy()


class TimesheetWindow(tk.Toplevel):
    """Сводка норм и детальный табель за месяц."""

    def __init__(self, app: "CalendarApp"):
        super().__init__(app.root)
        self.app = app
        self.year = app.year
        today = date.today()
        self.month = today.month if self.year == today.year else 1
        self.title("Табель рабочего времени")
        self.configure(bg=BG)
        self.transient(app.root)
        self.minsize(px(760), px(520))
        restore_geometry(self, app.db, "timesheet", px(900), px(650), px(760), px(520))
        track_geometry(self, app.db, "timesheet")
        self._build()
        self.refresh()
        self.protocol("WM_DELETE_WINDOW", self._close)

    def _build(self) -> None:
        header = tk.Frame(self, bg=CARD)
        header.pack(side="top", fill="x")
        inner = tk.Frame(header, bg=CARD)
        inner.pack(fill="x", padx=px(20), pady=px(12))
        left = tk.Frame(inner, bg=CARD)
        left.pack(side="left")
        tk.Label(
            left, text="Табель рабочего времени", bg=CARD, fg=TEXT,
            font=self.app.f["title"], anchor="w",
        ).pack(anchor="w")
        tk.Label(
            left, text="5-дневная рабочая неделя · производственный календарь РФ",
            bg=CARD, fg=MUTED, font=self.app.f["body"], anchor="w",
        ).pack(anchor="w")
        right = tk.Frame(inner, bg=CARD)
        right.pack(side="right")
        ttk.Button(
            right, text="Закрыть", style="Ghost.TButton", command=self._close,
        ).pack(side="right", padx=(px(10), 0))
        self.year_label = tk.Label(
            right, text=str(self.year), bg=CARD, fg=ACCENT,
            font=self.app.f["huge"],
        )
        self.year_label.pack(side="right")
        tk.Frame(self, bg=BORDER, height=1).pack(side="top", fill="x")

        self.nb = ttk.Notebook(self)
        self.nb.pack(fill="both", expand=True, padx=px(14), pady=px(10))

        self.summary_tab = tk.Frame(self.nb, bg=BG)
        self.month_tab = tk.Frame(self.nb, bg=BG)
        self.nb.add(self.summary_tab, text="Сводка за год")
        self.nb.add(self.month_tab, text="Табель за месяц")
        self._build_summary_tab()
        self._build_month_tab()

    def _build_summary_tab(self) -> None:
        top = tk.Frame(self.summary_tab, bg=BG)
        top.pack(fill="x", padx=px(12), pady=(px(10), px(6)))
        self.summary_top = tk.Label(
            top, text="", bg=BG, fg=MUTED, font=self.app.f["tiny"], anchor="w",
        )
        self.summary_top.pack(side="left")

        box = tk.Frame(self.summary_tab, bg=CARD)
        box.pack(fill="both", expand=True, padx=px(12))
        self.sum_tree = ttk.Treeview(
            box,
            columns=("month", "days", "work", "off", "short", "h40", "h36", "h24"),
            show="headings", selectmode="none", height=13,
        )
        cols = (
            ("month", "Месяц", 130, "w"),
            ("days", "Дней", 58, "center"),
            ("work", "Рабочих", 72, "center"),
            ("off", "Выходных/празд.", 118, "center"),
            ("short", "Сокр.", 54, "center"),
            ("h40", "40 ч", 68, "center"),
            ("h36", "36 ч", 68, "center"),
            ("h24", "24 ч", 68, "center"),
        )
        for col, title, width, anchor in cols:
            self.sum_tree.heading(col, text=title)
            self.sum_tree.column(col, width=px(width), minwidth=px(45), anchor=anchor)
        self.sum_tree.tag_configure(
            "total", background=BG,
            font=(self.app.f["body"][0], 9, "bold"),
        )
        sb = ttk.Scrollbar(box, orient="vertical", command=self.sum_tree.yview)
        sb.pack(side="right", fill="y")
        self.sum_tree.configure(yscrollcommand=sb.set)
        self.sum_tree.pack(side="left", fill="both", expand=True)

        bottom = tk.Frame(self.summary_tab, bg=BG)
        bottom.pack(fill="x", padx=px(12), pady=px(8))
        self.summary_info = tk.Label(
            bottom, text="", bg=BG, fg=MUTED, font=self.app.f["tiny"], anchor="w",
        )
        self.summary_info.pack(side="left")
        ttk.Button(
            bottom, text="Экспорт CSV", style="Accent.TButton",
            command=self._export_summary,
        ).pack(side="right")

    def _build_month_tab(self) -> None:
        top = tk.Frame(self.month_tab, bg=BG)
        top.pack(fill="x", padx=px(12), pady=(px(10), px(6)))
        tk.Label(
            top, text="Месяц:", bg=BG, fg=MUTED, font=self.app.f["body"],
        ).pack(side="left")
        self.month_var = tk.StringVar(value=MONTHS_NOM[self.month - 1])
        self.month_combo = ttk.Combobox(
            top, textvariable=self.month_var, state="readonly",
            values=MONTHS_NOM, width=13, font=self.app.f["body"],
        )
        self.month_combo.pack(side="left", padx=(px(6), px(10)))
        self.month_combo.bind("<<ComboboxSelected>>", self._on_month_selected)
        self.prev_btn = ttk.Button(
            top, text="‹", style="Icon.TButton", width=2,
            command=lambda: self._set_month(self.month - 1),
        )
        self.prev_btn.pack(side="left")
        self.next_btn = ttk.Button(
            top, text="›", style="Icon.TButton", width=2,
            command=lambda: self._set_month(self.month + 1),
        )
        self.next_btn.pack(side="left", padx=(px(4), 0))

        box = tk.Frame(self.month_tab, bg=CARD)
        box.pack(fill="both", expand=True, padx=px(12))
        self.month_tree = ttk.Treeview(
            box,
            columns=("date", "weekday", "status", "hours", "note", "rem"),
            show="headings", selectmode="browse",
        )
        cols = (
            ("date", "Дата", 94, "center"),
            ("weekday", "День недели", 105, "w"),
            ("status", "Статус", 180, "w"),
            ("hours", "Часы", 58, "center"),
            ("note", "Пометка", 240, "w"),
            ("rem", "Напоминания", 115, "center"),
        )
        for col, title, width, anchor in cols:
            self.month_tree.heading(col, text=title)
            self.month_tree.column(
                col, width=px(width), minwidth=px(45), anchor=anchor,
                stretch=(col == "note"),
            )
        self.month_tree.tag_configure("holiday", background=RED_BG)
        self.month_tree.tag_configure("weekend", background=WEEKEND_BG,
                                      foreground=MUTED)
        self.month_tree.tag_configure("workweekend", background=WORK_WEEKEND_BG)
        self.month_tree.tag_configure("short", background=SHORT_BG)
        self.month_tree.tag_configure(
            "today", font=(self.app.f["body"][0], 9, "bold"),
        )
        sb = ttk.Scrollbar(box, orient="vertical", command=self.month_tree.yview)
        sb.pack(side="right", fill="y")
        self.month_tree.configure(yscrollcommand=sb.set)
        self.month_tree.pack(side="left", fill="both", expand=True)

        bottom = tk.Frame(self.month_tab, bg=BG)
        bottom.pack(fill="x", padx=px(12), pady=px(8))
        self.month_summary = tk.Label(
            bottom, text="", bg=BG, fg=MUTED, font=self.app.f["tiny"], anchor="w",
        )
        self.month_summary.pack(side="left")
        ttk.Button(
            bottom, text="Экспорт CSV", style="Accent.TButton",
            command=self._export_month,
        ).pack(side="right")

    # ---------- обновление ----------

    def set_year(self, year: int) -> None:
        self.year = year
        self.refresh()

    def refresh(self) -> None:
        self.year_label.configure(text=str(self.year))
        self._refresh_summary()
        self._refresh_month()

    def _refresh_summary(self) -> None:
        for iid in self.sum_tree.get_children():
            self.sum_tree.delete(iid)
        total = year_stats(self.year)
        for m in range(1, 13):
            s = month_stats(self.year, m)
            self.sum_tree.insert(
                "", "end", iid=f"m{m}",
                values=(
                    MONTHS_NOM[m - 1], s.calendar_days, s.working_days,
                    s.off_days, s.shortened_days,
                    fmt_hours(s.hours40), fmt_hours(s.hours36), fmt_hours(s.hours24),
                ),
            )
        self.sum_tree.insert(
            "", "end", iid="total",
            values=(
                "Итого", total.calendar_days, total.working_days, total.off_days,
                total.shortened_days, fmt_hours(total.hours40),
                fmt_hours(total.hours36), fmt_hours(total.hours24),
            ),
            tags=("total",),
        )
        src = (
            "официальные данные производственного календаря"
            if year_has_official_data(self.year)
            else "автоматический расчёт по ТК РФ (официальных данных за этот год нет)"
        )
        self.summary_top.configure(text=src)
        self.summary_info.configure(
            text=(
                f"Праздничных дней: {total.holidays}  ·  "
                f"сокращённых: {total.shortened_days}  ·  "
                f"календарных: {total.calendar_days}"
            )
        )

    def _refresh_month(self) -> None:
        for iid in self.month_tree.get_children():
            self.month_tree.delete(iid)
        s = month_stats(self.year, self.month)
        notes = self.app.db.notes_for_year(self.year)
        rems = self.app.db.reminders_for_year(self.year)
        today = date.today()
        for info in month_days(self.year, self.month):
            d = info.date
            if info.is_holiday:
                status = "Праздник"
                if info.holiday_name:
                    status += f": {info.holiday_name}"
            else:
                status = info.short_status
            note = notes.get(d, "").replace("\n", " ")
            if len(note) > 100:
                note = note[:100] + "…"
            rem_text = ", ".join(r.at.strftime("%H:%M") for r in rems.get(d, []))
            if info.is_holiday or info.is_transfer:
                tag = "holiday"
            elif not info.is_working:
                tag = "weekend"
            elif info.is_weekend:
                tag = "workweekend"
            elif info.shortened:
                tag = "short"
            else:
                tag = ""
            tags = [tag] if tag else []
            if d == today:
                tags.append("today")
            self.month_tree.insert(
                "", "end",
                values=(
                    fmt_dmy(d), WEEKDAYS_FULL[d.weekday()], status,
                    fmt_hours(info.hours), note, rem_text,
                ),
                tags=tuple(tags),
            )
        self.month_var.set(MONTHS_NOM[self.month - 1])
        self.prev_btn.configure(state="normal" if self.month > 1 else "disabled")
        self.next_btn.configure(state="normal" if self.month < 12 else "disabled")
        self.month_summary.configure(
            text=(
                f"Рабочих: {s.working_days}  ·  выходных/праздничных: {s.off_days}  ·  "
                f"норма: {fmt_hours(s.hours40)} ч / {fmt_hours(s.hours36)} ч / "
                f"{fmt_hours(s.hours24)} ч (40/36/24 ч в неделю)"
            )
        )

    def _set_month(self, month: int) -> None:
        if 1 <= month <= 12:
            self.month = month
            self._refresh_month()

    def _on_month_selected(self, _event=None) -> None:
        try:
            self._set_month(MONTHS_NOM.index(self.month_var.get()) + 1)
        except ValueError:
            pass

    # ---------- экспорт ----------

    def _export_summary(self) -> None:
        total = year_stats(self.year)
        rows = [
            [f"Табель рабочего времени на {self.year} год"],
            ["5-дневная рабочая неделя"],
            [],
            ["Месяц", "Календарных дней", "Рабочих дней",
             "Выходных и праздничных", "Сокращённых дней",
             "Норма 40 ч", "Норма 36 ч", "Норма 24 ч"],
        ]
        for m in range(1, 13):
            s = month_stats(self.year, m)
            rows.append([
                MONTHS_NOM[m - 1], s.calendar_days, s.working_days,
                s.off_days, s.shortened_days, fmt_hours(s.hours40),
                fmt_hours(s.hours36), fmt_hours(s.hours24),
            ])
        rows.append([
            "Итого", total.calendar_days, total.working_days, total.off_days,
            total.shortened_days, fmt_hours(total.hours40),
            fmt_hours(total.hours36), fmt_hours(total.hours24),
        ])
        rows.append([])
        rows.append([f"Праздничных дней: {total.holidays}"])
        rows.append([
            "Источник: официальный производственный календарь РФ"
            if year_has_official_data(self.year)
            else "Источник: расчёт по ТК РФ (официальных данных за год нет)"
        ])
        self._save_csv(rows, f"Табель_{self.year}.csv")

    def _export_month(self) -> None:
        s = month_stats(self.year, self.month)
        notes = self.app.db.notes_for_year(self.year)
        rems = self.app.db.reminders_for_year(self.year)
        rows = [
            [f"Табель за {MONTHS_NOM[self.month - 1].lower()} {self.year}"],
            ["5-дневная рабочая неделя"],
            [],
            ["Дата", "День недели", "Статус", "Часы", "Пометка", "Напоминания"],
        ]
        for info in month_days(self.year, self.month):
            d = info.date
            if info.is_holiday:
                status = "Праздник"
                if info.holiday_name:
                    status += f": {info.holiday_name}"
            else:
                status = info.short_status
            note = notes.get(d, "").replace("\n", " ")
            rem_text = ", ".join(r.at.strftime("%H:%M") for r in rems.get(d, []))
            rows.append([
                fmt_dmy(d), WEEKDAYS_FULL[d.weekday()], status,
                fmt_hours(info.hours), note, rem_text,
            ])
        rows.append([])
        rows.append([
            "Итого", "", f"Рабочих: {s.working_days}",
            f"Норма 40 ч: {fmt_hours(s.hours40)}",
            f"Норма 36 ч: {fmt_hours(s.hours36)}",
            f"Норма 24 ч: {fmt_hours(s.hours24)}",
        ])
        self._save_csv(
            rows, f"Табель_{MONTHS_NOM[self.month - 1]}_{self.year}.csv")

    def _save_csv(self, rows: list[list], initialfile: str) -> None:
        path = filedialog.asksaveasfilename(
            parent=self,
            title="Сохранить в CSV",
            defaultextension=".csv",
            initialfile=initialfile,
            filetypes=[("CSV", "*.csv"), ("Все файлы", "*.*")],
        )
        if not path:
            return
        try:
            with open(path, "w", encoding="utf-8-sig", newline="") as f:
                writer = csv.writer(f, delimiter=";")
                writer.writerows(rows)
        except OSError as exc:
            messagebox.showerror(
                "Ошибка", f"Не удалось сохранить файл:\n{exc}", parent=self)
            return
        if messagebox.askyesno(
            "Готово", f"Файл сохранён:\n{path}\n\nОткрыть его?", parent=self,
        ):
            open_path(path)

    def _close(self) -> None:
        save_geometry(self, self.app.db, "timesheet")
        self.app.timesheet_window = None
        self.destroy()


class HelpWindow(tk.Toplevel):
    def __init__(self, app: "CalendarApp"):
        super().__init__(app.root)
        self.app = app
        self.title("Справка")
        self.configure(bg=BG)
        self.transient(app.root)
        self.minsize(px(560), px(440))
        restore_geometry(self, app.db, "help", px(720), px(640), px(560), px(440))
        track_geometry(self, app.db, "help")
        self._build()
        self.protocol("WM_DELETE_WINDOW", self._close)

    def _build(self) -> None:
        header = tk.Frame(self, bg=CARD)
        header.pack(side="top", fill="x")
        inner = tk.Frame(header, bg=CARD)
        inner.pack(fill="x", padx=px(20), pady=px(14))
        tk.Label(
            inner, text=APP_TITLE, bg=CARD, fg=TEXT,
            font=self.app.f["title"], anchor="w",
        ).pack(side="left")
        tk.Label(
            inner, text=f"версия {APP_VERSION}", bg=CARD, fg=MUTED,
            font=self.app.f["body"],
        ).pack(side="right", pady=(px(8), 0))
        tk.Frame(self, bg=BORDER, height=1).pack(side="top", fill="x")

        footer = tk.Frame(self, bg=CARD)
        footer.pack(side="bottom", fill="x")
        tk.Frame(footer, bg=BORDER, height=1).pack(side="top", fill="x")
        fbtn = tk.Frame(footer, bg=CARD)
        fbtn.pack(fill="x", padx=px(20), pady=px(10))
        ttk.Button(
            fbtn, text="Закрыть", style="Accent.TButton", command=self._close,
        ).pack(side="right")
        ttk.Button(
            fbtn, text="Открыть папку данных", style="Ghost.TButton",
            command=lambda: open_path(data_dir()),
        ).pack(side="left")

        body = tk.Frame(self, bg=BG)
        body.pack(fill="both", expand=True, padx=px(16), pady=px(12))
        box = tk.Frame(body, bg=CARD)
        box.pack(fill="both", expand=True)
        text = tk.Text(
            box, wrap="word", font=self.app.f["body"], bg=CARD, fg=TEXT,
            relief="flat", bd=0, padx=px(14), pady=px(12),
            spacing1=px(1), spacing3=px(3),
        )
        sb = ttk.Scrollbar(box, orient="vertical", command=text.yview)
        sb.pack(side="right", fill="y")
        text.configure(yscrollcommand=sb.set)
        text.pack(side="left", fill="both", expand=True)
        text.insert("1.0", self._content())
        text.configure(state="disabled")

    def _content(self) -> str:
        return f"""ВОЗМОЖНОСТИ

• Календарь на 12 месяцев любого года (от 1 до 9999).
• При наведении на дату рядом с курсором появляется подсказка:
  день недели, статус дня и часы, пометка, напоминания и выделение.
• Клик по дню открывает окно заметки и напоминаний.
• Группа дней выделяется правой кнопкой мыши (или протяжкой):
  задайте текстовую пометку и цвет ячеек. Цвет можно менять как для
  всей группы, так и отдельно для одного дня; пометку или всё
  выделение можно изменить/снять правым кликом по выделенному дню.
• Пометка — любой текст: дела, дни рождения, комментарии к табелю.
• Напоминание можно поставить один раз или настроить повтор:
  каждый год, каждый месяц или каждую неделю.
• Напоминания проверяются, пока программа запущена; при наступлении
  времени появляется окно с возможностью отложить на 10 минут.
• Табель рабочего времени: сводка по месяцам и детальная таблица
  за месяц с пометками и напоминаниями. Экспорт в CSV (Excel).
• Телефонная книга: импорт и экспорт vCard (.vcf) — формат, который
  понимают «Контакты» на Android. Несколько телефонов и адресов,
  поиск, заметки. Файл .vcf можно отправить на телефон и открыть
  через «Контакты» → «Импорт».
• Секундомер с кругами и несколько таймеров одновременно. У каждого
  таймера есть название и пометка; отсчёт виден в окне и в трее.
• Статистика: сколько времени работает компьютер, когда включён,
  сколько работала программа, число и длительность сессий.
• Масштаб интерфейса 70–200 %: увеличивает календарь, шрифты и окна.
• Темы оформления: светлая, тёмная и несколько цветовых схем —
  выбираются в «Настройки» → «Тема» или в меню «Настройки».
• Автозапуск при входе в Windows и сворачивание в системный трей.
• Положение и размер окон запоминаются автоматически.

ТРЕЙ И АВТОЗАПУСК

• При закрытии окна программа остаётся в трее (значок рядом с часами).
  Двойной щелчок по значку открывает календарь, правый щелчок — меню.
• В трее показывается обратный отсчёт запущенных таймеров; по
  завершении появляется уведомление и звуковой сигнал.
• Автозапуск включается в «Настройках». При входе в Windows программа
  запускается свёрнутой в трей. Отключить трей можно там же.

КАК СЧИТАЕТСЯ ТАБЕЛЬ

• Пятидневная рабочая неделя с выходными в субботу и воскресенье.
• Праздники — по статье 112 ТК РФ (новогодние каникулы, 23 февраля,
  8 марта, 1 мая, 9 мая, 12 июня, 4 ноября).
• Для 2011–2027 гг. встроены официальные переносы выходных
  и сокращённые предпраздничные дни.
• Для остальных лет программа рассчитывает календарь автоматически:
  праздник, выпавший на выходной, переносится на следующий рабочий
  день; день перед праздником сокращается на 1 час. Точные переносы
  на будущие годы устанавливаются отдельными нормативными актами,
  поэтому для «неофициальных» лет расчёт может немного отличаться.
• Норма часов: 40-часовая неделя — 8 ч в день, 36-часовая — 7,2 ч,
  24-часовая — 4,8 ч; предпраздничный день короче на 1 час.
• Особые нерабочие дни 2020–2021 гг. по отдельным указам
  (карантин и т.п.) в норму рабочего времени не включены.

ДАННЫЕ

• База SQLite, контакты и настройки лежат рядом с exe-файлом:
  {DB_PATH}
• Для переноса данных достаточно скопировать папку с программой.
• Кнопка «Открыть папку данных» есть в «Настройках» и меню «Файл».

ГОРЯЧИЕ КЛАВИШИ

• Ctrl+T — перейти к сегодняшнему дню
• Ctrl+R — список напоминаний
• Ctrl+P — телефонная книга
• Ctrl+Shift+T — секундомер и таймеры
• Ctrl+, — настройки
• Ctrl++ / Ctrl+− — увеличить / уменьшить масштаб
• F1 — эта справка
• ← / → — предыдущий / следующий год
• Ctrl+S — сохранить заметку в окне дня
• Esc — закрыть окно
"""

    def _close(self) -> None:
        save_geometry(self, self.app.db, "help")
        self.app.help_window = None
        self.destroy()


class PhonebookWindow(tk.Toplevel):
    """Телефонная книга с импортом и экспортом vCard для Android."""

    def __init__(self, app: "CalendarApp"):
        super().__init__(app.root)
        self.app = app
        self.current_id: int | None = None
        self._contacts: dict[int, Contact] = {}
        self.title("Телефонная книга")
        self.configure(bg=BG)
        self.transient(app.root)
        self.minsize(px(820), px(540))
        restore_geometry(self, app.db, "phonebook", px(960), px(640),
                         px(820), px(540))
        track_geometry(self, app.db, "phonebook")
        self.search_var = tk.StringVar()
        self.search_var.trace_add("write", lambda *_: self.refresh())
        self._build()
        self.refresh()
        self.protocol("WM_DELETE_WINDOW", self._close)
        self.bind("<Escape>", lambda _e: self._close())

    # ---------- интерфейс ----------

    def _build(self) -> None:
        header = tk.Frame(self, bg=CARD)
        header.pack(side="top", fill="x")
        inner = tk.Frame(header, bg=CARD)
        inner.pack(fill="x", padx=px(20), pady=px(12))

        left = tk.Frame(inner, bg=CARD)
        left.pack(side="left")
        tk.Label(left, text="Телефонная книга", bg=CARD, fg=TEXT,
                 font=self.app.f["title"], anchor="w").pack(anchor="w")
        tk.Label(left, text="контакты в формате vCard (.vcf) — совместимо с Android",
                 bg=CARD, fg=MUTED, font=self.app.f["tiny"],
                 anchor="w").pack(anchor="w")

        right = tk.Frame(inner, bg=CARD)
        right.pack(side="right")
        ttk.Button(right, text="Импорт .vcf", style="Ghost.TButton",
                   command=self._import).pack(side="left")
        ttk.Button(right, text="Экспорт .vcf", style="Accent.TButton",
                   command=self._export).pack(side="left", padx=(px(6), 0))

        toolbar = tk.Frame(header, bg=CARD)
        toolbar.pack(fill="x", padx=px(20), pady=(0, px(10)))
        tk.Label(toolbar, text="Поиск:", bg=CARD, fg=MUTED,
                 font=self.app.f["body"]).pack(side="left")
        search = ttk.Entry(toolbar, textvariable=self.search_var, width=36)
        search.pack(side="left", padx=(px(6), px(12)))
        self.count_label = tk.Label(toolbar, text="", bg=CARD, fg=MUTED,
                                    font=self.app.f["body"])
        self.count_label.pack(side="left")
        self.status_var = tk.StringVar(value="Выберите контакт или добавьте новый.")
        tk.Label(toolbar, textvariable=self.status_var, bg=CARD, fg=MUTED,
                 font=self.app.f["tiny"]).pack(side="right")
        tk.Frame(self, bg=BORDER, height=1).pack(side="top", fill="x")

        footer = tk.Frame(self, bg=CARD)
        footer.pack(side="bottom", fill="x")
        tk.Frame(footer, bg=BORDER, height=1).pack(side="top", fill="x")
        fbtn = tk.Frame(footer, bg=CARD)
        fbtn.pack(fill="x", padx=px(20), pady=px(10))
        ttk.Button(fbtn, text="Закрыть", style="Ghost.TButton",
                   command=self._close).pack(side="right")

        body = tk.Frame(self, bg=BG)
        body.pack(fill="both", expand=True, padx=px(16), pady=px(12))
        body.grid_columnconfigure(0, weight=3)
        body.grid_columnconfigure(1, weight=2)
        body.grid_rowconfigure(0, weight=1)

        tree_box = tk.Frame(body, bg=CARD)
        tree_box.grid(row=0, column=0, sticky="nsew", padx=(0, px(10)))
        self.tree = ttk.Treeview(
            tree_box, columns=("name", "phone", "email"),
            show="headings", selectmode="browse",
        )
        for col, title, width, anchor in (
            ("name", "Имя", 160, "w"),
            ("phone", "Телефон", 180, "w"),
            ("email", "E-mail", 190, "w"),
        ):
            self.tree.heading(col, text=title, anchor=anchor)
            self.tree.column(col, width=px(width), minwidth=px(60), anchor=anchor)
        sb = ttk.Scrollbar(tree_box, orient="vertical", command=self.tree.yview)
        sb.pack(side="right", fill="y")
        self.tree.configure(yscrollcommand=sb.set)
        self.tree.pack(side="left", fill="both", expand=True)
        self.tree.bind("<<TreeviewSelect>>", self._on_select)

        form = tk.Frame(body, bg=CARD)
        form.grid(row=0, column=1, sticky="nsew")
        form.grid_columnconfigure(1, weight=1)
        pad = {"padx": px(14), "pady": px(6)}
        tk.Label(form, text="Карточка контакта", bg=CARD, fg=TEXT,
                 font=self.app.f["big"]).grid(
            row=0, column=0, columnspan=2, sticky="w",
            padx=px(14), pady=(px(12), px(6)))

        tk.Label(form, text="Имя", bg=CARD, fg=MUTED,
                 font=self.app.f["body_bold"]).grid(
            row=1, column=0, sticky="nw", **pad)
        self.name_entry = ttk.Entry(form)
        self.name_entry.grid(row=1, column=1, sticky="ew", **pad)

        tk.Label(form, text="Телефоны", bg=CARD, fg=MUTED,
                 font=self.app.f["body_bold"]).grid(
            row=2, column=0, sticky="nw", **pad)
        self.phones_entry = ttk.Entry(form)
        self.phones_entry.grid(row=2, column=1, sticky="ew", **pad)
        tk.Label(form, text="несколько номеров — через ;", bg=CARD, fg=MUTED,
                 font=self.app.f["tiny"]).grid(
            row=3, column=1, sticky="w", padx=px(14))

        tk.Label(form, text="E-mail", bg=CARD, fg=MUTED,
                 font=self.app.f["body_bold"]).grid(
            row=4, column=0, sticky="nw", **pad)
        self.email_entry = ttk.Entry(form)
        self.email_entry.grid(row=4, column=1, sticky="ew", **pad)
        tk.Label(form, text="несколько адресов — через ;", bg=CARD, fg=MUTED,
                 font=self.app.f["tiny"]).grid(
            row=5, column=1, sticky="w", padx=px(14))

        tk.Label(form, text="Заметка", bg=CARD, fg=MUTED,
                 font=self.app.f["body_bold"]).grid(
            row=6, column=0, sticky="nw", **pad)
        self.note_text = tk.Text(
            form, height=6, width=20, wrap="word", font=self.app.f["body"],
            bg=CARD, fg=TEXT, relief="flat", bd=0,
            highlightthickness=1, highlightbackground=BORDER,
            highlightcolor=ACCENT,
        )
        self.note_text.grid(row=6, column=1, sticky="nsew", **pad)
        form.grid_rowconfigure(6, weight=1)

        buttons = tk.Frame(form, bg=CARD)
        buttons.grid(row=7, column=0, columnspan=2, sticky="ew",
                     padx=px(14), pady=px(12))
        ttk.Button(buttons, text="Сохранить", style="Accent.TButton",
                   command=self._save).pack(side="right")
        ttk.Button(buttons, text="Новый", style="Ghost.TButton",
                   command=self._new).pack(side="right", padx=(0, px(8)))
        ttk.Button(buttons, text="Удалить", style="Danger.TButton",
                   command=self._delete).pack(side="left")

    # ---------- данные ----------

    def refresh(self) -> None:
        contacts = self.app.db.all_contacts(self.search_var.get())
        self._contacts = {c.id: c for c in contacts if c.id is not None}
        for iid in self.tree.get_children():
            self.tree.delete(iid)
        for contact in contacts:
            if contact.id is None:
                continue
            phone = contact.phones[0] if contact.phones else ""
            if len(contact.phones) > 1:
                phone += f"  +{len(contact.phones) - 1}"
            self.tree.insert(
                "", "end", iid=str(contact.id),
                values=(contact.title, phone, contact.email_text),
            )
        total = self.app.db.contact_count()
        shown = len(contacts)
        self.count_label.configure(
            text=(f"Показано: {shown} из {total}" if self.search_var.get().strip()
                  else f"Всего контактов: {total}"))
        if self.current_id is not None and self.current_id in self._contacts:
            self.tree.selection_set(str(self.current_id))
            self.tree.see(str(self.current_id))

    def _on_select(self, _event=None) -> None:
        selection = self.tree.selection()
        if not selection:
            return
        try:
            contact_id = int(selection[0])
        except ValueError:
            return
        contact = self._contacts.get(contact_id)
        if contact is None:
            return
        self.current_id = contact_id
        self.name_entry.delete(0, "end")
        self.name_entry.insert(0, contact.name)
        self.phones_entry.delete(0, "end")
        self.phones_entry.insert(0, "; ".join(contact.phones))
        self.email_entry.delete(0, "end")
        self.email_entry.insert(0, "; ".join(contact.emails))
        self.note_text.delete("1.0", "end")
        self.note_text.insert("1.0", contact.note)
        self.status_var.set(f"Контакт №{contact_id}")

    def _new(self) -> None:
        self.current_id = None
        self.tree.selection_remove(*self.tree.selection())
        self.name_entry.delete(0, "end")
        self.phones_entry.delete(0, "end")
        self.email_entry.delete(0, "end")
        self.note_text.delete("1.0", "end")
        self.name_entry.focus_set()
        self.status_var.set("Новый контакт")

    @staticmethod
    def _split_values(text: str) -> list[str]:
        values = []
        for chunk in re.split(r"[;\n]+", text):
            chunk = chunk.strip()
            if chunk and chunk not in values:
                values.append(chunk)
        return values

    def _save(self) -> None:
        name = self.name_entry.get().strip()
        phones = self._split_values(self.phones_entry.get())
        emails = self._split_values(self.email_entry.get())
        note = self.note_text.get("1.0", "end").strip()
        if not name and not phones:
            messagebox.showinfo(
                "Контакты", "Укажите имя или хотя бы один телефон.", parent=self)
            return
        contact = Contact(
            id=self.current_id, name=name, phones=phones,
            emails=emails, note=note,
        )
        if self.current_id is None:
            self.current_id = self.app.db.add_contact(contact)
        else:
            self.app.db.update_contact(contact)
        self.refresh()
        self.status_var.set("Сохранено")
        self.app.flash_status(f"Контакт сохранён: {contact.title}")

    def _delete(self) -> None:
        if self.current_id is None:
            messagebox.showinfo("Контакты", "Сначала выберите контакт.", parent=self)
            return
        contact = self._contacts.get(self.current_id)
        title = contact.title if contact else "контакт"
        if not messagebox.askyesno(
                "Удалить контакт", f"Удалить «{title}»?", parent=self):
            return
        self.app.db.delete_contact(self.current_id)
        self.current_id = None
        self._new()
        self.refresh()
        self.status_var.set("Контакт удалён")

    def _import(self) -> None:
        paths = filedialog.askopenfilenames(
            parent=self,
            title="Импорт контактов",
            initialdir=str(data_dir()),
            filetypes=[("vCard", "*.vcf *.vcard"), ("Все файлы", "*.*")],
        )
        if not paths:
            return
        existing = {
            (c.name.casefold(), tuple(p.casefold() for p in c.phones))
            for c in self.app.db.all_contacts()
        }
        added = skipped = failed = 0
        for path in paths:
            try:
                contacts = load_vcards(path)
            except OSError as exc:
                failed += 1
                messagebox.showerror(
                    "Импорт", f"Не удалось прочитать файл:\n{path}\n\n{exc}",
                    parent=self)
                continue
            for contact in contacts:
                key = (contact.name.casefold(),
                       tuple(p.casefold() for p in contact.phones))
                if key in existing:
                    skipped += 1
                    continue
                self.app.db.add_contact(contact)
                existing.add(key)
                added += 1
        self.refresh()
        self.status_var.set(f"Импорт: добавлено {added}, пропущено {skipped}")
        messagebox.showinfo(
            "Импорт контактов",
            f"Добавлено: {added}\nПропущено дубликатов: {skipped}"
            + (f"\nОшибок чтения: {failed}" if failed else ""),
            parent=self,
        )

    def _export(self) -> None:
        contacts = self.app.db.all_contacts()
        if not contacts:
            messagebox.showinfo(
                "Экспорт", "В телефонной книге пока нет контактов.", parent=self)
            return
        path = filedialog.asksaveasfilename(
            parent=self,
            title="Экспорт контактов для Android",
            initialdir=str(data_dir()),
            initialfile=f"contacts_{date.today():%Y-%m-%d}.vcf",
            defaultextension=".vcf",
            filetypes=[("vCard", "*.vcf"), ("Все файлы", "*.*")],
        )
        if not path:
            return
        try:
            save_vcards(path, contacts)
        except OSError as exc:
            messagebox.showerror("Экспорт", f"Не удалось сохранить файл:\n{exc}",
                                 parent=self)
            return
        messagebox.showinfo(
            "Экспорт контактов",
            f"Сохранено контактов: {len(contacts)}\n\n{path}\n\n"
            "На Android откройте файл через «Контакты» → «Импорт».",
            parent=self,
        )
        self.status_var.set(f"Экспортировано: {len(contacts)}")

    def _close(self) -> None:
        save_geometry(self, self.app.db, "phonebook")
        self.app.phonebook_window = None
        self.destroy()


class ToolsWindow(tk.Toplevel):
    """Секундомер, несколько таймеров и статистика компьютера."""

    def __init__(self, app: "CalendarApp", tab: str = "timers"):
        super().__init__(app.root)
        self.app = app
        self.tools = app.tools
        self.title("Секундомер, таймеры и статистика")
        self.configure(bg=BG)
        self.transient(app.root)
        self.minsize(px(720), px(520))
        restore_geometry(self, app.db, "tools", px(820), px(620),
                         px(720), px(520))
        track_geometry(self, app.db, "tools")
        self._last_history = 0.0
        self._timer_ids: tuple[int, ...] = ()
        self._build()
        if tab == "uptime":
            self.nb.select(2)
        elif tab == "stopwatch":
            self.nb.select(0)
        else:
            self.nb.select(1)
        self.refresh_all()
        self.protocol("WM_DELETE_WINDOW", self._close)
        self.bind("<Escape>", lambda _e: self._close())

    # ---------- интерфейс ----------

    def _build(self) -> None:
        header = tk.Frame(self, bg=CARD)
        header.pack(side="top", fill="x")
        inner = tk.Frame(header, bg=CARD)
        inner.pack(fill="x", padx=px(20), pady=px(12))
        tk.Label(inner, text="Инструменты", bg=CARD, fg=TEXT,
                 font=self.app.f["title"]).pack(side="left")
        tk.Label(inner, text="секундомер · таймеры · время работы компьютера",
                 bg=CARD, fg=MUTED, font=self.app.f["tiny"]).pack(
            side="left", padx=(px(10), 0), pady=(px(7), 0))
        tk.Frame(self, bg=BORDER, height=1).pack(side="top", fill="x")

        footer = tk.Frame(self, bg=CARD)
        footer.pack(side="bottom", fill="x")
        tk.Frame(footer, bg=BORDER, height=1).pack(side="top", fill="x")
        fbtn = tk.Frame(footer, bg=CARD)
        fbtn.pack(fill="x", padx=px(20), pady=px(9))
        ttk.Button(fbtn, text="Закрыть", style="Ghost.TButton",
                   command=self._close).pack(side="right")

        self.nb = ttk.Notebook(self)
        self.nb.pack(fill="both", expand=True, padx=px(14), pady=px(10))
        self.stop_tab = tk.Frame(self.nb, bg=BG)
        self.timers_tab = tk.Frame(self.nb, bg=BG)
        self.uptime_tab = tk.Frame(self.nb, bg=BG)
        self.nb.add(self.stop_tab, text="Секундомер")
        self.nb.add(self.timers_tab, text="Таймеры")
        self.nb.add(self.uptime_tab, text="Компьютер")
        self.nb.bind("<<NotebookTabChanged>>", lambda _e: self.refresh_all())
        self._build_stopwatch()
        self._build_timers()
        self._build_uptime()

    def _build_stopwatch(self) -> None:
        box = tk.Frame(self.stop_tab, bg=CARD)
        box.pack(fill="both", expand=True, padx=px(10), pady=px(10))
        self.sw_label = tk.Label(
            box, text="00:00:00.00", bg=CARD, fg=TEXT,
            font=(self.app.f["huge"][0], int(34 * USER_SCALE), "bold"),
        )
        self.sw_label.pack(pady=(px(18), px(8)))
        buttons = tk.Frame(box, bg=CARD)
        buttons.pack(pady=px(6))
        self.sw_toggle_btn = ttk.Button(
            buttons, text="Старт", style="Accent.TButton",
            command=self._sw_toggle)
        self.sw_toggle_btn.pack(side="left", padx=px(4))
        ttk.Button(buttons, text="Круг", style="Ghost.TButton",
                   command=self._sw_lap).pack(side="left", padx=px(4))
        ttk.Button(buttons, text="Сброс", style="Ghost.TButton",
                   command=self._sw_reset).pack(side="left", padx=px(4))

        laps_box = tk.Frame(box, bg=CARD)
        laps_box.pack(fill="both", expand=True, padx=px(20), pady=(px(10), px(16)))
        self.laps_tree = ttk.Treeview(
            laps_box, columns=("n", "time", "delta"),
            show="headings", selectmode="browse", height=8,
        )
        for col, title, width in (
            ("n", "Круг", 70), ("time", "Время", 150), ("delta", "Отрезок", 150),
        ):
            self.laps_tree.heading(col, text=title)
            self.laps_tree.column(col, width=px(width), anchor="center")
        sb = ttk.Scrollbar(laps_box, orient="vertical",
                           command=self.laps_tree.yview)
        sb.pack(side="right", fill="y")
        self.laps_tree.configure(yscrollcommand=sb.set)
        self.laps_tree.pack(side="left", fill="both", expand=True)

    def _build_timers(self) -> None:
        box = tk.Frame(self.timers_tab, bg=CARD)
        box.pack(fill="both", expand=True, padx=px(10), pady=px(10))
        form = tk.Frame(box, bg=CARD)
        form.pack(fill="x", padx=px(12), pady=(px(10), px(6)))
        tk.Label(form, text="Название", bg=CARD, fg=MUTED,
                 font=self.app.f["tiny"]).grid(row=0, column=0, sticky="w")
        tk.Label(form, text="Пометка", bg=CARD, fg=MUTED,
                 font=self.app.f["tiny"]).grid(row=0, column=1, sticky="w",
                                               padx=(px(6), 0))
        tk.Label(form, text="Длительность", bg=CARD, fg=MUTED,
                 font=self.app.f["tiny"]).grid(row=0, column=2, sticky="w",
                                               padx=(px(6), 0))
        self.timer_name = ttk.Entry(form)
        self.timer_name.grid(row=1, column=0, sticky="ew", padx=(0, px(6)))
        self.timer_note = ttk.Entry(form)
        self.timer_note.grid(row=1, column=1, sticky="ew", padx=(0, px(6)))
        self.timer_duration = ttk.Entry(form, width=12)
        self.timer_duration.insert(0, "00:05:00")
        self.timer_duration.grid(row=1, column=2, sticky="ew", padx=(0, px(6)))
        ttk.Button(form, text="Добавить", style="Accent.TButton",
                   command=self._add_timer).grid(row=1, column=3, sticky="e")
        form.grid_columnconfigure(0, weight=2)
        form.grid_columnconfigure(1, weight=3)
        form.grid_columnconfigure(2, weight=1)
        tk.Label(box, text="Формат длительности: ММ:СС или Ч:ММ:СС. "
                           "Можно запустить несколько таймеров одновременно.",
                 bg=CARD, fg=MUTED, font=self.app.f["tiny"]).pack(
            anchor="w", padx=px(12))
        self.timer_name.bind("<Return>", lambda _e: self.timer_note.focus_set())
        self.timer_note.bind("<Return>", lambda _e: self.timer_duration.focus_set())
        self.timer_duration.bind("<Return>", lambda _e: self._add_timer())

        tree_box = tk.Frame(box, bg=CARD)
        tree_box.pack(fill="both", expand=True, padx=px(12), pady=px(6))
        self.timers_tree = ttk.Treeview(
            tree_box, columns=("name", "note", "remaining", "state"),
            show="headings", selectmode="extended",
        )
        for col, title, width, anchor in (
            ("name", "Название", 190, "w"),
            ("note", "Пометка", 230, "w"),
            ("remaining", "Осталось", 110, "center"),
            ("state", "Состояние", 100, "center"),
        ):
            self.timers_tree.heading(col, text=title)
            self.timers_tree.column(col, width=px(width), minwidth=px(60),
                                    anchor=anchor)
        sb = ttk.Scrollbar(tree_box, orient="vertical",
                           command=self.timers_tree.yview)
        sb.pack(side="right", fill="y")
        self.timers_tree.configure(yscrollcommand=sb.set)
        self.timers_tree.pack(side="left", fill="both", expand=True)
        self.timers_tree.tag_configure("done", foreground=PAST_FG)
        self.timers_tree.tag_configure("running", foreground=GREEN)
        self.timers_tree.tag_configure("paused", foreground=SHORT)

        actions = tk.Frame(box, bg=CARD)
        actions.pack(fill="x", padx=px(12), pady=(0, px(10)))
        ttk.Button(actions, text="Старт", style="Accent.TButton",
                   command=lambda: self._timer_action("start")).pack(side="left")
        ttk.Button(actions, text="Пауза", style="Ghost.TButton",
                   command=lambda: self._timer_action("pause")).pack(
            side="left", padx=(px(6), 0))
        ttk.Button(actions, text="Сброс", style="Ghost.TButton",
                   command=lambda: self._timer_action("reset")).pack(
            side="left", padx=(px(6), 0))
        ttk.Button(actions, text="+1 мин", style="Ghost.TButton",
                   command=lambda: self._timer_action("add", 60)).pack(
            side="left", padx=(px(6), 0))
        ttk.Button(actions, text="−1 мин", style="Ghost.TButton",
                   command=lambda: self._timer_action("add", -60)).pack(
            side="left", padx=(px(6), 0))
        ttk.Button(actions, text="Удалить", style="Danger.TButton",
                   command=lambda: self._timer_action("delete")).pack(side="right")

    def _build_uptime(self) -> None:
        box = tk.Frame(self.uptime_tab, bg=CARD)
        box.pack(fill="both", expand=True, padx=px(10), pady=px(10))
        top = tk.Frame(box, bg=CARD)
        top.pack(fill="x", padx=px(12), pady=(px(12), px(6)))
        tk.Label(top, text="Время работы компьютера и статистика программы",
                 bg=CARD, fg=TEXT, font=self.app.f["big"]).pack(side="left")
        ttk.Button(top, text="Обновить", style="Ghost.TButton",
                   command=self.refresh_uptime).pack(side="right")

        self.stat_vars: dict[str, tk.StringVar] = {}
        grid = tk.Frame(box, bg=CARD)
        grid.pack(fill="x", padx=px(12), pady=px(4))
        fields = [
            ("uptime", "Компьютер работает"),
            ("boot", "Включён с"),
            ("session", "Текущая сессия программы"),
            ("launches", "Запусков программы"),
            ("total", "Всего наработано"),
            ("average", "Средняя сессия"),
            ("longest", "Самая долгая сессия"),
            ("max_uptime", "Максимальный замеченный аптайм"),
            ("today", "Сессий сегодня"),
        ]
        for index, (key, title) in enumerate(fields):
            row, col = divmod(index, 3)
            card = tk.Frame(grid, bg=WORKING_BG, highlightthickness=1,
                            highlightbackground=BORDER)
            card.grid(row=row, column=col, sticky="nsew",
                      padx=px(4), pady=px(4))
            tk.Label(card, text=title, bg=WORKING_BG, fg=MUTED,
                     font=self.app.f["tiny"], anchor="w").pack(
                fill="x", padx=px(10), pady=(px(6), 0))
            var = tk.StringVar(value="—")
            self.stat_vars[key] = var
            tk.Label(card, textvariable=var, bg=WORKING_BG, fg=TEXT,
                     font=self.app.f["body_bold"], anchor="w").pack(
                fill="x", padx=px(10), pady=(0, px(6)))
        for col in range(3):
            grid.grid_columnconfigure(col, weight=1)

        tk.Label(box, text="Последние сессии программы", bg=CARD, fg=TEXT,
                 font=self.app.f["body_bold"]).pack(
            anchor="w", padx=px(16), pady=(px(10), px(4)))
        hist_box = tk.Frame(box, bg=CARD)
        hist_box.pack(fill="both", expand=True, padx=px(12), pady=(0, px(12)))
        self.history_tree = ttk.Treeview(
            hist_box, columns=("started", "duration", "status"),
            show="headings", height=6,
        )
        for col, title, width, anchor in (
            ("started", "Начало", 200, "w"),
            ("duration", "Длительность", 140, "center"),
            ("status", "Статус", 130, "center"),
        ):
            self.history_tree.heading(col, text=title)
            self.history_tree.column(col, width=px(width), anchor=anchor)
        sb = ttk.Scrollbar(hist_box, orient="vertical",
                           command=self.history_tree.yview)
        sb.pack(side="right", fill="y")
        self.history_tree.configure(yscrollcommand=sb.set)
        self.history_tree.pack(side="left", fill="both", expand=True)

    # ---------- секундомер ----------

    def _sw_toggle(self) -> None:
        self.tools.stopwatch.toggle()
        self.refresh_stopwatch()

    def _sw_reset(self) -> None:
        self.tools.stopwatch.reset()
        self._rebuild_laps()
        self.refresh_stopwatch()

    def _sw_lap(self) -> None:
        if self.tools.stopwatch.elapsed() > 0:
            self.tools.stopwatch.lap()
            self._rebuild_laps()

    def _rebuild_laps(self) -> None:
        for iid in self.laps_tree.get_children():
            self.laps_tree.delete(iid)
        laps = self.tools.stopwatch.laps
        for index in range(len(laps)):
            self.laps_tree.insert(
                "", "end",
                values=(
                    index + 1,
                    fmt_stopwatch(laps[index]),
                    fmt_stopwatch(self.tools.stopwatch.lap_delta(index)),
                ),
            )
        if laps:
            self.laps_tree.yview_moveto(1.0)

    def refresh_stopwatch(self) -> None:
        if not self.winfo_exists():
            return
        self.sw_label.configure(text=fmt_stopwatch(self.tools.stopwatch.elapsed()))
        self.sw_toggle_btn.configure(
            text="Пауза" if self.tools.stopwatch.running else "Старт")

    # ---------- таймеры ----------

    def _add_timer(self) -> None:
        try:
            seconds = parse_duration(self.timer_duration.get())
        except ValueError as exc:
            messagebox.showerror("Таймер", str(exc), parent=self)
            return
        name = self.timer_name.get().strip()
        if not name:
            name = f"Таймер {len(self.tools.timers) + 1}"
        note = self.timer_note.get().strip()
        item = self.tools.add_timer(name, note, seconds)
        self.timer_name.delete(0, "end")
        self.timer_note.delete(0, "end")
        self.app.persist_timers()
        self.app.refresh_tray_menu()
        self._rebuild_timers()
        if self.timers_tree.exists(str(item.id)):
            self.timers_tree.selection_set(str(item.id))
            self.timers_tree.see(str(item.id))
        self.timer_name.focus_set()

    def _selected_timer_ids(self) -> list[int]:
        result = []
        for iid in self.timers_tree.selection():
            try:
                result.append(int(iid))
            except ValueError:
                pass
        return result

    def _timer_action(self, action: str, seconds: int = 0) -> None:
        ids = self._selected_timer_ids()
        if not ids:
            messagebox.showinfo(
                "Таймеры", "Выберите таймер в таблице.", parent=self)
            return
        for timer_id in ids:
            if action == "start":
                self.tools.start(timer_id)
            elif action == "pause":
                self.tools.pause(timer_id)
            elif action == "reset":
                self.tools.reset(timer_id)
            elif action == "add":
                self.tools.add_time(timer_id, seconds)
            elif action == "delete":
                self.tools.remove_timer(timer_id)
        self.app.persist_timers()
        self.app.refresh_tray_menu()
        self._rebuild_timers()
        self.app.update_tray()

    def _rebuild_timers(self) -> None:
        selected = set(self.timers_tree.selection())
        for iid in self.timers_tree.get_children():
            self.timers_tree.delete(iid)
        for item in self.tools.timers:
            self.timers_tree.insert(
                "", "end", iid=str(item.id),
                values=(
                    item.title,
                    item.note,
                    fmt_clock(item.remaining),
                    item.status_text(),
                ),
                tags=(item.state,),
            )
        self._timer_ids = tuple(t.id for t in self.tools.timers)
        for iid in selected:
            if self.timers_tree.exists(iid):
                self.timers_tree.selection_add(iid)

    def refresh_timers(self) -> None:
        if not self.winfo_exists():
            return
        ids = tuple(t.id for t in self.tools.timers)
        if ids != self._timer_ids:
            self._rebuild_timers()
            return
        for item in self.tools.timers:
            iid = str(item.id)
            if not self.timers_tree.exists(iid):
                continue
            self.timers_tree.item(
                iid,
                values=(
                    item.title,
                    item.note,
                    fmt_clock(item.remaining),
                    item.status_text(),
                ),
                tags=(item.state,),
            )

    # ---------- статистика ----------

    def refresh_uptime(self) -> None:
        if not self.winfo_exists():
            return
        now = datetime.now()
        up = uptime_seconds()
        boot = boot_time()
        current = max(0.0, (now - self.app.session_started).total_seconds())
        stats = self.app.db.session_stats()
        count = max(1, stats["count"])
        total = stats["total"] + current
        average = total / count
        longest = max(stats["longest"], current)
        values = {
            "uptime": fmt_span(up),
            "boot": boot.strftime("%d.%m.%Y %H:%M"),
            "session": fmt_span(current),
            "launches": str(stats["count"]),
            "total": fmt_span(total),
            "average": fmt_span(average),
            "longest": fmt_span(longest),
            "max_uptime": fmt_span(self.app.max_uptime),
            "today": str(stats["today"]),
        }
        for key, value in values.items():
            if key in self.stat_vars:
                self.stat_vars[key].set(value)

        monotonic_now = time.monotonic()
        if monotonic_now - self._last_history > 20:
            self._last_history = monotonic_now
            self._refresh_history()

    def _refresh_history(self) -> None:
        for iid in self.history_tree.get_children():
            self.history_tree.delete(iid)
        now = datetime.now()
        for row in self.app.db.recent_sessions(15):
            if row["ended"] is None:
                duration = max(0.0, (now - row["started"]).total_seconds())
                status = "сейчас"
            else:
                duration = row["duration"]
                status = "завершена"
            self.history_tree.insert(
                "", "end",
                values=(
                    row["started"].strftime("%d.%m.%Y %H:%M:%S"),
                    fmt_span(duration),
                    status,
                ),
            )

    def refresh_all(self) -> None:
        self.refresh_stopwatch()
        self.refresh_timers()
        self.refresh_uptime()
        self.refresh_stopwatch()

    def _close(self) -> None:
        save_geometry(self, self.app.db, "tools")
        self.app.tools_window = None
        self.destroy()


class SettingsWindow(tk.Toplevel):
    """Масштаб интерфейса, автозапуск и поведение при закрытии."""

    def __init__(self, app: "CalendarApp"):
        super().__init__(app.root)
        self.app = app
        self.title("Настройки")
        self.configure(bg=BG)
        self.transient(app.root)
        self.resizable(False, False)
        restore_geometry(self, app.db, "settings", px(620), px(500),
                         px(560), px(430))
        track_geometry(self, app.db, "settings")
        self.scale_var = tk.StringVar(value=str(int(USER_SCALE * 100)))
        self.autostart_var = tk.BooleanVar(value=autostart.is_enabled())
        self.tray_var = tk.BooleanVar(
            value=app.db.get_setting("close_to_tray", "1") == "1")
        self._build()
        self.protocol("WM_DELETE_WINDOW", self._close)
        self.bind("<Escape>", lambda _e: self._close())

    def _build(self) -> None:
        header = tk.Frame(self, bg=CARD)
        header.pack(side="top", fill="x")
        inner = tk.Frame(header, bg=CARD)
        inner.pack(fill="x", padx=px(20), pady=px(14))
        tk.Label(inner, text="Настройки", bg=CARD, fg=TEXT,
                 font=self.app.f["title"]).pack(side="left")
        tk.Frame(self, bg=BORDER, height=1).pack(side="top", fill="x")

        footer = tk.Frame(self, bg=CARD)
        footer.pack(side="bottom", fill="x")
        tk.Frame(footer, bg=BORDER, height=1).pack(side="top", fill="x")
        fbtn = tk.Frame(footer, bg=CARD)
        fbtn.pack(fill="x", padx=px(20), pady=px(10))
        ttk.Button(fbtn, text="Сохранить", style="Accent.TButton",
                   command=self._save).pack(side="right")
        ttk.Button(fbtn, text="Отмена", style="Ghost.TButton",
                   command=self._close).pack(side="right", padx=(0, px(8)))

        body = tk.Frame(self, bg=BG)
        body.pack(fill="both", expand=True, padx=px(16), pady=px(12))

        scale_box = tk.Frame(body, bg=CARD)
        scale_box.pack(fill="x", pady=(0, px(8)))
        tk.Label(scale_box, text="Масштаб интерфейса", bg=CARD, fg=TEXT,
                 font=self.app.f["body_bold"]).pack(
            anchor="w", padx=px(14), pady=(px(10), 0))
        tk.Label(scale_box, text="Размер календаря, шрифтов и всех окон. "
                                 "Можно менять клавишами Ctrl + / Ctrl −.",
                 bg=CARD, fg=MUTED, font=self.app.f["tiny"]).pack(
            anchor="w", padx=px(14))
        row = tk.Frame(scale_box, bg=CARD)
        row.pack(anchor="w", padx=px(14), pady=px(8))
        values = ["70", "80", "90", "100", "110", "120", "130", "140",
                  "150", "160", "175", "200"]
        self.scale_combo = ttk.Combobox(
            row, textvariable=self.scale_var, values=values,
            width=6, state="readonly",
        )
        self.scale_combo.pack(side="left")
        tk.Label(row, text="%", bg=CARD, fg=MUTED,
                 font=self.app.f["body"]).pack(side="left", padx=(px(4), 0))

        tray_box = tk.Frame(body, bg=CARD)
        tray_box.pack(fill="x", pady=(0, px(8)))
        tk.Label(tray_box, text="Запуск и трей", bg=CARD, fg=TEXT,
                 font=self.app.f["body_bold"]).pack(
            anchor="w", padx=px(14), pady=(px(10), 0))
        tk.Checkbutton(
            tray_box, text="Запускать при входе в Windows (свёрнутым в трей)",
            variable=self.autostart_var, bg=CARD, fg=TEXT,
            activebackground=CARD, selectcolor=ACCENT_SOFT,
            font=self.app.f["body"], anchor="w",
        ).pack(fill="x", padx=px(10), pady=(px(4), 0))
        tk.Checkbutton(
            tray_box, text="При закрытии окна сворачивать в системный трей",
            variable=self.tray_var, bg=CARD, fg=TEXT,
            activebackground=CARD, selectcolor=ACCENT_SOFT,
            font=self.app.f["body"], anchor="w",
        ).pack(fill="x", padx=px(10), pady=(px(2), px(8)))

        theme_box = tk.Frame(body, bg=CARD)
        theme_box.pack(fill="x", pady=(0, px(8)))
        tk.Label(theme_box, text="Тема", bg=CARD, fg=TEXT,
                 font=self.app.f["body_bold"]).pack(
            anchor="w", padx=px(14), pady=(px(10), 0))
        tk.Label(theme_box, text="Цветовая схема интерфейса.",
                 bg=CARD, fg=MUTED, font=self.app.f["tiny"]).pack(
            anchor="w", padx=px(14))
        theme_row = tk.Frame(theme_box, bg=CARD)
        theme_row.pack(anchor="w", padx=px(14), pady=px(8))
        self.theme_var = tk.StringVar(value=self.app.theme or "light")
        self.theme_combo = ttk.Combobox(
            theme_row, textvariable=self.theme_var, values=theme_names(),
            width=18, state="readonly", font=self.app.f["body"],
        )
        self.theme_combo.pack(side="left")
        tk.Label(theme_row, text=f"Текущая тема: {theme_display(self.theme or 'light')}",
                 bg=CARD, fg=MUTED, font=self.app.f["tiny"]).pack(
            side="left", padx=(px(8), 0))

        data_box = tk.Frame(body, bg=CARD)
        data_box.pack(fill="x")
        tk.Label(data_box, text="Папка данных", bg=CARD, fg=TEXT,
                 font=self.app.f["body_bold"]).pack(
            anchor="w", padx=px(14), pady=(px(10), 0))
        tk.Label(data_box, text=str(data_dir()), bg=CARD, fg=MUTED,
                 font=self.app.f["tiny"], wraplength=px(540),
                 justify="left").pack(anchor="w", padx=px(14), pady=(0, px(4)))
        tk.Label(data_box, text="Здесь лежат calendar.db, контакты и настройки — "
                               "рядом с exe-файлом.",
                 bg=CARD, fg=MUTED, font=self.app.f["tiny"]).pack(
            anchor="w", padx=px(14))
        ttk.Button(data_box, text="Открыть папку", style="Ghost.TButton",
                   command=lambda: open_path(data_dir())).pack(
            anchor="w", padx=px(14), pady=px(10))
        if not autostart.is_enabled() and sys.platform != "win32":
            tk.Label(data_box, text="Автозапуск доступен только в Windows.",
                     bg=CARD, fg=RED, font=self.app.f["tiny"]).pack(
                anchor="w", padx=px(14), pady=(0, px(8)))

    def _save(self) -> None:
        try:
            percent = int(self.scale_var.get())
        except ValueError:
            percent = int(USER_SCALE * 100)
        percent = max(70, min(200, percent))
        try:
            autostart.set_enabled(self.autostart_var.get())
        except Exception as exc:  # noqa: BLE001
            messagebox.showerror("Автозапуск", str(exc), parent=self)
            return
        self.app.set_close_to_tray(self.tray_var.get())
        self.app.db.set_setting("ui_scale", str(percent))
        theme_name = self.theme_var.get().strip() or "light"
        self.app.apply_theme(theme_name)
        self._close()
        if percent != int(round(USER_SCALE * 100)):
            self.app.apply_ui_scale(percent)
        else:
            self.app.flash_status("Настройки сохранены")

    def _close(self) -> None:
        save_geometry(self, self.app.db, "settings")
        self.app.settings_window = None
        self.destroy()


class ReminderPopup(tk.Toplevel):
    def __init__(self, app: "CalendarApp", reminder: Reminder,
                 occurrence: datetime, remaining: int):
        super().__init__(app.root)
        self.app = app
        self.reminder = reminder
        self.occurrence = occurrence
        self.remaining = remaining
        self._closed = False
        self.title("Напоминание")
        self.configure(bg=CARD)
        self.resizable(False, False)
        self.transient(app.root)
        self._build()
        self._center()
        self.protocol("WM_DELETE_WINDOW", self._ok)
        self.bind("<Escape>", lambda _e: self._ok())
        self.bind("<Return>", lambda _e: self._ok())
        self.after(100, self._activate)

    def _build(self) -> None:
        tk.Frame(self, bg=ACCENT, height=px(5)).pack(side="top", fill="x")
        body = tk.Frame(self, bg=CARD)
        body.pack(fill="both", expand=True, padx=px(22), pady=px(16))

        tk.Label(
            body, text="НАПОМИНАНИЕ", bg=CARD, fg=ACCENT,
            font=self.app.f["body_bold"], anchor="w",
        ).pack(anchor="w")

        time_row = tk.Frame(body, bg=CARD)
        time_row.pack(fill="x", pady=(px(8), px(4)))
        tk.Label(
            time_row, text=self.occurrence.strftime("%H:%M"), bg=CARD, fg=TEXT,
            font=self.app.f["huge"],
        ).pack(side="left")
        tk.Label(
            time_row, text=fmt_date_ru(self.occurrence.date()), bg=CARD, fg=MUTED,
            font=self.app.f["body"],
        ).pack(side="left", padx=(px(12), 0), pady=(px(8), 0))

        tk.Label(
            body, text=self.reminder.text, bg=CARD, fg=TEXT,
            font=self.app.f["big"], anchor="w", justify="left",
            wraplength=px(360),
        ).pack(anchor="w", pady=(px(8), px(10)))

        info = self.reminder.repeat_text()
        if self.remaining:
            info += f"  ·  ещё в очереди: {self.remaining}"
        tk.Label(
            body, text=info, bg=CARD, fg=MUTED,
            font=self.app.f["tiny"], anchor="w",
        ).pack(anchor="w")

        buttons = tk.Frame(body, bg=CARD)
        buttons.pack(fill="x", pady=(px(16), 0))
        ttk.Button(
            buttons, text="Отложить 10 мин", style="Ghost.TButton",
            command=self._snooze,
        ).pack(side="left")
        ttk.Button(
            buttons, text="ОК", style="Accent.TButton", command=self._ok,
        ).pack(side="right")

    def _center(self) -> None:
        self.update_idletasks()
        w, h = self.winfo_width(), self.winfo_height()
        sw, sh = self.winfo_screenwidth(), self.winfo_screenheight()
        x = (sw - w) // 2
        y = max(40, (sh - h) // 3)
        self.geometry(f"+{x}+{y}")

    def _activate(self) -> None:
        try:
            self.attributes("-topmost", True)
        except tk.TclError:
            pass
        try:
            self.grab_set()
        except tk.TclError:
            pass
        self.focus_force()
        try:
            self.app.root.bell()
        except tk.TclError:
            pass

    def _ok(self) -> None:
        self._finish()

    def _snooze(self) -> None:
        self.app.snooze_reminder(self.reminder)
        self._finish()

    def _finish(self) -> None:
        if self._closed:
            return
        self._closed = True
        try:
            self.grab_release()
        except tk.TclError:
            pass
        self.destroy()
        self.app._popup_closed()


class CalendarApp:
    def __init__(self, root: tk.Tk, start_minimized: bool = False):
        global USER_SCALE, SCALE
        self.root = root
        self.db = Database()
        try:
            saved_scale = int(self.db.get_setting("ui_scale", "100"))
        except ValueError:
            saved_scale = 100
        USER_SCALE = max(0.7, min(2.0, saved_scale / 100))
        SCALE = DPI_SCALE * USER_SCALE
        self.f = build_fonts(root)
        self.theme = set_active_theme(self.db.get_setting("theme", "light") or "light")
        self.year = self._initial_year()
        self.notes: dict[date, str] = {}
        self.reminders: dict[date, list[Reminder]] = {}
        self.highlights: dict[date, DayHighlight] = {}
        self.right_selection: set[date] = set()
        self.right_anchor: date | None = None
        self.right_dragged: bool = False
        self.cards: list[MonthCard] = []
        self.columns = 0
        self.day_dialog: DayDialog | None = None
        self.reminders_window: RemindersWindow | None = None
        self.timesheet_window: TimesheetWindow | None = None
        self.help_window: HelpWindow | None = None
        self.phonebook_window: PhonebookWindow | None = None
        self.tools_window: ToolsWindow | None = None
        self.settings_window: SettingsWindow | None = None
        self._popup: ReminderPopup | None = None
        self._popup_queue: list[tuple[Reminder, datetime]] = []
        self._snoozes: list[tuple[datetime, Reminder]] = []
        self._status_after: str | None = None
        self.tooltip: DayTooltip | None = None
        self._tooltip_after: str | None = None
        self._tooltip_hide_after: str | None = None
        self._tooltip_info = None
        self._tooltip_xy: tuple[int, int] = (0, 0)
        self._reminder_after: str | None = None
        self._popup_after: str | None = None
        self._tool_after: str | None = None
        self._tray_after: str | None = None
        self._geom_after: str | None = None
        self._last_tray_second = 0
        self._last_uptime_check = 0.0
        self._closing = False
        self._start_minimized = start_minimized
        self.close_to_tray = self.db.get_setting("close_to_tray", "1") == "1"
        self._tray_hint_shown = False

        self.tools = TimeTools()
        self.tools.load_json(self.db.get_setting("timers_state", ""))
        try:
            self.max_uptime = float(self.db.get_setting("max_uptime", "0") or 0)
        except ValueError:
            self.max_uptime = 0.0
        self.session_started = datetime.now()
        self.db.close_stale_sessions()
        self.session_id = self.db.start_session(self.session_started)

        self._setup_window()
        self._setup_styles()
        self._build_ui()
        self._load_data()
        self._redraw_all()
        self._update_year_summary()
        self._bind_keys()
        self.tray = TrayController(self)
        self._update_max_uptime()
        self.root.protocol("WM_DELETE_WINDOW", self._on_close)
        self.root.bind("<Configure>", self._on_root_configure, add="+")
        self.root.after(600, self._startup)
        self.root.after(200, self._tool_tick)
        self.root.after(300, self._poll_tray)
        if start_minimized:
            self.root.after(500, self._start_minimized_mode)

    # ---------- окно и стили ----------

    def _initial_year(self) -> int:
        raw = self.db.get_setting("year", "")
        try:
            year = int(raw)
        except ValueError:
            year = date.today().year
        return year if 1 <= year <= 9999 else date.today().year

    def _setup_window(self) -> None:
        self.root.title(APP_TITLE)
        self.root.configure(bg=BG)
        sw, sh = self.root.winfo_screenwidth(), self.root.winfo_screenheight()
        min_w = min(px(700), 900, sw - px(40))
        min_h = min(px(500), 640, sh - px(100))
        self.root.minsize(max(640, min_w), max(480, min_h))

        geom = self.db.get_setting("geometry", "")
        restored = False
        match = re.fullmatch(r"(\d+)x(\d+)([+-]\d+)([+-]\d+)", geom)
        if match:
            w, h, x, y = map(int, match.groups())
            if (w >= 720 and h >= 520
                    and -w + 120 < x < sw - 120
                    and 0 <= y < sh - 100):
                self.root.geometry(geom)
                restored = True
        if not restored:
            w = min(px(1120), sw - px(40))
            h = min(px(880), sh - px(100))
            x = max(0, (sw - w) // 2)
            y = max(0, (sh - h) // 3)
            self.root.geometry(f"{w}x{h}+{x}+{y}")

    def _setup_styles(self) -> None:
        style = ttk.Style(self.root)
        try:
            style.theme_use("clam")
        except tk.TclError:
            pass
        f = self.f
        style.configure(".", font=f["body"], background=BG, foreground=TEXT)
        style.configure("TButton", font=f["button"], padding=(px(10), px(5)))
        style.configure("Accent.TButton", background=ACCENT, foreground="#ffffff",
                        borderwidth=0, focusthickness=0)
        style.map(
            "Accent.TButton",
            background=[("active", ACCENT_DARK), ("pressed", ACCENT_DARK),
                        ("disabled", ACCENT_DISABLED)],
            foreground=[("disabled", DISABLED_FG)],
        )
        style.configure("Ghost.TButton", background=CARD, foreground=TEXT,
                        bordercolor=BORDER, lightcolor=CARD, darkcolor=CARD)
        style.map(
            "Ghost.TButton",
            background=[("active", GHOST_ACTIVE), ("pressed", GHOST_PRESSED)],
        )
        style.configure("Danger.TButton", background=DANGER_BG, foreground=RED,
                        bordercolor=DANGER_BORDER, lightcolor=DANGER_BG,
                        darkcolor=DANGER_BG)
        style.map(
            "Danger.TButton",
            background=[("active", DANGER_ACTIVE), ("pressed", DANGER_PRESSED)],
        )
        style.configure("Icon.TButton", font=f["big"], padding=(px(9), px(1)))
        style.configure("TEntry", fieldbackground=FIELD_BG, foreground=TEXT,
                        padding=px(4), bordercolor=BORDER,
                        lightcolor=BORDER, darkcolor=BORDER)
        style.configure("TCombobox", fieldbackground=FIELD_BG, foreground=TEXT,
                        padding=px(3))
        style.map("TCombobox", fieldbackground=[("readonly", FIELD_BG)])
        style.configure("Treeview", background=FIELD_BG,
                        fieldbackground=FIELD_BG, foreground=TEXT,
                        rowheight=px(26), font=f["body"], borderwidth=0)
        style.configure("Treeview.Heading", font=f["body_bold"],
                        background=HEADING_BG, foreground=TEXT,
                        padding=(px(6), px(5)), relief="flat")
        style.map("Treeview",
                  background=[("selected", ACCENT_SOFT)],
                  foreground=[("selected", TEXT)])
        style.map("Treeview.Heading",
                  background=[("active", HEADING_ACTIVE)])
        style.configure("TNotebook", background=BG, borderwidth=0)
        style.configure("TNotebook.Tab", font=f["body"],
                        padding=(px(14), px(6)))
        style.map("TNotebook.Tab",
                  background=[("selected", CARD)],
                  foreground=[("selected", ACCENT_DARK)])
        style.configure("TScrollbar", background=SCROLLBAR, troughcolor=BG,
                        bordercolor=BG, arrowcolor=MUTED)

    # ---------- интерфейс ----------

    def _build_theme_menu(self, parent: tk.Menu) -> tk.Menu:
        menu = tk.Menu(parent, tearoff=0, font=self.f["body"])
        current = self.theme or "light"
        for tname in theme_names():
            var = tk.BooleanVar(value=(tname == current))
            menu.add_checkbutton(
                label=theme_display(tname),
                variable=var,
                command=(lambda n=tname: self.root.after(0, lambda: self.apply_theme(n))),
            )
        return menu

    def _build_menu(self) -> None:
        menubar = tk.Menu(self.root, tearoff=0)
        file_menu = tk.Menu(menubar, tearoff=0, font=self.f["body"])
        file_menu.add_command(label="Телефонная книга",
                              command=self.open_phonebook,
                              accelerator="Ctrl+P")
        file_menu.add_command(label="Открыть папку данных",
                              command=lambda: open_path(data_dir()))
        file_menu.add_separator()
        file_menu.add_command(label="Выход", command=self.quit_app)
        menubar.add_cascade(label="Файл", menu=file_menu)

        tools_menu = tk.Menu(menubar, tearoff=0, font=self.f["body"])
        tools_menu.add_command(label="Секундомер и таймеры",
                               command=lambda: self.open_tools("timers"),
                               accelerator="Ctrl+Shift+T")
        tools_menu.add_command(label="Статистика компьютера",
                               command=lambda: self.open_tools("uptime"))
        tools_menu.add_command(label="Табель рабочего времени",
                               command=self.open_timesheet)
        menubar.add_cascade(label="Инструменты", menu=tools_menu)

        settings_menu = tk.Menu(menubar, tearoff=0, font=self.f["body"])
        settings_menu.add_command(label="Увеличить масштаб",
                                  command=lambda: self._zoom_by(10),
                                  accelerator="Ctrl++")
        settings_menu.add_command(label="Уменьшить масштаб",
                                  command=lambda: self._zoom_by(-10),
                                  accelerator="Ctrl+-")
        settings_menu.add_separator()
        self._tray_menu_var = tk.BooleanVar(value=self.close_to_tray)
        settings_menu.add_checkbutton(
            label="Сворачивать в трей при закрытии",
            variable=self._tray_menu_var,
            command=lambda: self.set_close_to_tray(self._tray_menu_var.get()),
        )
        settings_menu.add_cascade(
            label="Тема", menu=self._build_theme_menu(settings_menu),
        )
        settings_menu.add_command(label="Настройки…",
                                  command=self.open_settings,
                                  accelerator="Ctrl+,")
        menubar.add_cascade(label="Настройки", menu=settings_menu)

        help_menu = tk.Menu(menubar, tearoff=0, font=self.f["body"])
        help_menu.add_command(label="Справка", command=self.open_help,
                              accelerator="F1")
        help_menu.add_command(label="О программе", command=self._about)
        menubar.add_cascade(label="Справка", menu=help_menu)
        self.root.configure(menu=menubar)

    def _build_ui(self) -> None:
        self._build_menu()
        header = tk.Frame(self.root, bg=CARD)
        header.pack(side="top", fill="x")
        hi = tk.Frame(header, bg=CARD)
        hi.pack(fill="x", padx=px(18), pady=px(10))

        title_box = tk.Frame(hi, bg=CARD)
        title_box.pack(side="left")
        tk.Label(
            title_box, text=APP_TITLE, bg=CARD, fg=TEXT,
            font=self.f["title"], anchor="w",
        ).pack(anchor="w")
        tk.Label(
            title_box,
            text="календарь · контакты · таймеры · табель",
            bg=CARD, fg=MUTED, font=self.f["subtitle"], anchor="w",
        ).pack(anchor="w")

        self.summary_label = tk.Label(
            hi, text="", bg=CARD, fg=MUTED, font=self.f["tiny"], anchor="e",
        )
        self.summary_label.pack(side="right")

        controls = tk.Frame(header, bg=CARD)
        controls.pack(fill="x", padx=px(18), pady=(0, px(6)))

        year_box = tk.Frame(controls, bg=CARD)
        year_box.pack(side="left")
        ttk.Button(
            year_box, text="‹", style="Icon.TButton", width=2,
            command=lambda: self.set_year(self.year - 1),
        ).pack(side="left")
        self.year_var = tk.StringVar(value=str(self.year))
        self.year_entry = ttk.Entry(
            year_box, textvariable=self.year_var, width=6, justify="center",
            font=self.f["year"],
        )
        self.year_entry.pack(side="left", padx=px(3))
        self.year_entry.bind("<Return>", lambda _e: self._apply_year(True))
        self.year_entry.bind("<FocusOut>", lambda _e: self._apply_year(False))
        self.year_entry.bind("<FocusIn>",
                             lambda _e: self.year_entry.select_range(0, "end"))
        self.year_entry.bind("<Escape>", self._reset_year_entry)
        ttk.Button(
            year_box, text="›", style="Icon.TButton", width=2,
            command=lambda: self.set_year(self.year + 1),
        ).pack(side="left")

        ttk.Button(
            controls, text="Сегодня", style="Ghost.TButton",
            command=self.go_today,
        ).pack(side="left", padx=(px(10), 0))
        tk.Frame(controls, bg=BORDER, width=1,
                 height=px(24)).pack(side="left", padx=px(10), fill="y")
        ttk.Button(
            controls, text="Табель", style="Ghost.TButton",
            command=self.open_timesheet,
        ).pack(side="left")
        ttk.Button(
            controls, text="Напоминания", style="Ghost.TButton",
            command=self.open_reminders,
        ).pack(side="left", padx=(px(6), 0))
        ttk.Button(
            controls, text="Телефон", style="Ghost.TButton",
            command=self.open_phonebook,
        ).pack(side="left", padx=(px(6), 0))
        more = ttk.Menubutton(controls, text="Ещё ▾", style="Ghost.TButton")
        more_menu = tk.Menu(more, tearoff=0, font=self.f["body"])
        more_menu.add_command(label="Секундомер и таймеры",
                              command=lambda: self.open_tools("timers"))
        more_menu.add_command(label="Статистика компьютера",
                              command=lambda: self.open_tools("uptime"))
        more_menu.add_separator()
        more_menu.add_command(label="Настройки…", command=self.open_settings)
        more_menu.add_command(label="Справка", command=self.open_help)
        more.configure(menu=more_menu)
        more.pack(side="left", padx=(px(6), 0))

        sub = tk.Frame(header, bg=CARD)
        sub.pack(fill="x", padx=px(18), pady=(0, px(9)))
        legend = tk.Frame(sub, bg=CARD)
        legend.pack(side="left")
        for color, label in (
            (RED, "праздник"), (WEEKEND, "выходной"),
            (SHORT, "сокращённый"), (NOTE, "заметка"),
            (REMINDER, "напоминание"),
        ):
            item = tk.Frame(legend, bg=CARD)
            item.pack(side="left", padx=(0, px(12)))
            tk.Label(item, text="●", bg=CARD, fg=color,
                     font=self.f["tiny"]).pack(side="left")
            tk.Label(item, text=label, bg=CARD, fg=MUTED,
                     font=self.f["tiny"]).pack(side="left", padx=(px(2), 0))
        tk.Frame(header, bg=BORDER, height=1).pack(fill="x")

        footer = tk.Frame(self.root, bg=CARD)
        footer.pack(side="bottom", fill="x")
        tk.Frame(footer, bg=BORDER, height=1).pack(side="top", fill="x")
        self.status_var = tk.StringVar(value=DEFAULT_STATUS)
        tk.Label(
            footer, textvariable=self.status_var, bg=CARD, fg=MUTED,
            font=self.f["tiny"], anchor="w", justify="left",
        ).pack(fill="x", padx=px(18), pady=px(6))

        body = tk.Frame(self.root, bg=BG)
        body.pack(fill="both", expand=True)
        self.scroll_canvas = tk.Canvas(
            body, bg=BG, highlightthickness=0, bd=0,
        )
        self.scrollbar = ttk.Scrollbar(
            body, orient="vertical", command=self.scroll_canvas.yview,
        )
        self.scrollbar.pack(side="right", fill="y")
        self.scroll_canvas.pack(side="left", fill="both", expand=True)
        self.inner = tk.Frame(self.scroll_canvas, bg=BG)
        self.inner_id = self.scroll_canvas.create_window(
            (0, 0), window=self.inner, anchor="nw",
        )
        self.inner.bind("<Configure>", self._on_inner_configure)
        self.scroll_canvas.bind("<Configure>", self._on_canvas_configure)

        for month in range(1, 13):
            self.cards.append(MonthCard(self.inner, self, month))
        self.columns = 4
        self._relayout()

        for widget in [self.scroll_canvas, self.inner, *self.cards]:
            widget.bind("<MouseWheel>", self._on_wheel)
            widget.bind("<Button-4>", self._on_wheel)
            widget.bind("<Button-5>", self._on_wheel)

    def _relayout(self) -> None:
        cols = max(1, min(4, self.columns))
        for i, card in enumerate(self.cards):
            card.grid(row=i // cols, column=i % cols,
                      padx=px(6), pady=px(6), sticky="n")
        for c in range(4):
            self.inner.grid_columnconfigure(c, weight=1 if c < cols else 0)
        self.inner.update_idletasks()
        self.scroll_canvas.configure(
            scrollregion=self.scroll_canvas.bbox("all"))

    def _on_inner_configure(self, _event=None) -> None:
        self.scroll_canvas.configure(
            scrollregion=self.scroll_canvas.bbox("all"))

    def _on_canvas_configure(self, event: tk.Event) -> None:
        self.scroll_canvas.itemconfigure(self.inner_id, width=event.width)
        cols = max(1, min(4, (event.width - px(8)) // (px(252) + px(12))))
        if cols != self.columns:
            self.columns = cols
            self._relayout()

    def _on_wheel(self, event: tk.Event):
        self.hide_day_tooltip()
        if getattr(event, "num", None) == 4:
            step = -3
        elif getattr(event, "num", None) == 5:
            step = 3
        else:
            step = -3 if event.delta > 0 else 3
        self.scroll_canvas.yview_scroll(step, "units")
        return "break"

    # ---------- данные ----------

    def _load_data(self) -> None:
        self.notes = self.db.notes_for_year(self.year)
        self.reminders = self.db.reminders_for_year(self.year)
        self.highlights = self.db.highlight_map(self.year)

    def _redraw_all(self) -> None:
        for card in self.cards:
            card.redraw()

    def refresh_data(self) -> None:
        self._load_data()
        self._redraw_all()
        self._update_year_summary()
        if self.timesheet_window and self.timesheet_window.winfo_exists():
            self.timesheet_window.refresh()
        if self.reminders_window and self.reminders_window.winfo_exists():
            self.reminders_window.refresh()

    # ---------- выделение дней правой кнопкой ----------

    def _redraw_cards_for(self, dates) -> None:
        months = {(d.year, d.month) for d in dates}
        if not months:
            return
        for card in self.cards:
            if (card.year, card.month) in months:
                card.redraw()

    def date_at_pointer(self) -> date | None:
        """Дата под курсором на любой карточке месяца."""
        try:
            root_x, root_y = self.root.winfo_pointerxy()
        except tk.TclError:
            return None
        for card in self.cards:
            try:
                x = root_x - card.winfo_rootx()
                y = root_y - card.winfo_rooty()
            except tk.TclError:
                continue
            info = card._cell_at(x, y)
            if info is not None:
                return info.date
        return None

    def begin_right_selection(self, d: date) -> None:
        self.hide_day_tooltip()
        self.right_anchor = d
        self.right_dragged = False
        self.right_selection = {d}
        self._redraw_cards_for({d})
        self.flash_status(
            "Выделение: протяните правой кнопкой по нужным дням и отпустите.")

    def extend_right_selection(self, d: date) -> None:
        if self.right_anchor is None:
            return
        if d != self.right_anchor:
            self.right_dragged = True
        lo, hi = sorted((self.right_anchor, d))
        days: set[date] = set()
        cur = lo
        while cur <= hi:
            days.add(cur)
            cur += timedelta(days=1)
        old = self.right_selection
        self.right_selection = days
        self._redraw_cards_for(old | days)
        self.flash_status(f"Выделено дней: {len(days)}")

    def finish_right_selection(self) -> None:
        old = self.right_selection
        anchor = self.right_anchor
        self.right_selection = set()
        self.right_anchor = None
        extra = {anchor} if anchor is not None else set()
        self._redraw_cards_for(old | extra)
        self.right_dragged = False

    def open_highlight_dialog(
        self,
        dates,
        highlight: DayHighlight | None = None,
        active_date: date | None = None,
    ) -> None:
        HighlightDialog(self, dates, highlight=highlight, active_date=active_date)

    def _update_year_summary(self) -> None:
        s = year_stats(self.year)
        self.summary_label.configure(
            text=(
                f"Рабочих дней: {s.working_days}   ·   "
                f"норма 40 ч: {fmt_hours(s.hours40)} ч   ·   "
                f"выходных/праздничных: {s.off_days}"
            )
        )

    def on_hover(self, info) -> None:
        self._cancel_status_flash()
        if info is None:
            self.status_var.set(DEFAULT_STATUS)
            self.hide_day_tooltip()
            return
        d = info.date
        parts = [
            fmt_date_ru(d, with_weekday=True),
            info.status_text,
            f"{fmt_hours(info.hours)} ч",
        ]
        note = self.notes.get(d, "")
        if note:
            first = note.splitlines()[0].strip()
            if len(first) > 80:
                first = first[:80] + "…"
            parts.append("пометка: " + first)
        rems = self.reminders.get(d, [])
        if rems:
            times = ", ".join(
                r.at.strftime("%H:%M") + f" ({r.repeat_text()})"
                for r in rems
            )
            parts.append("напоминания: " + times)
        highlight = self.highlights.get(d)
        if highlight is not None:
            text = highlight.label or "без пометки"
            parts.append(f"выделение: {text}")
        self.status_var.set("  ·  ".join(parts))

    # ---------- всплывающая подсказка о дне ----------

    def day_tooltip_lines(self, info) -> list[str]:
        d = info.date
        lines = [
            fmt_date_ru(d, with_weekday=True),
            f"{info.status_text} · {fmt_hours(info.hours)} ч",
        ]
        highlight = self.highlights.get(d)
        if highlight is not None:
            lines.append("Выделение: " + (highlight.label or "без пометки"))
        note = self.notes.get(d, "").strip()
        if note:
            note_lines = note.splitlines()
            text = "\n".join(note_lines[:4])
            if len(note_lines) > 4:
                text += "\n…"
            if len(text) > 260:
                text = text[:260].rstrip() + "…"
            lines.append("Пометка:\n" + text)
        rems = self.reminders.get(d, [])
        if rems:
            times = ", ".join(
                r.at.strftime("%H:%M") + f" ({r.repeat_text()})"
                for r in rems[:4]
            )
            if len(rems) > 4:
                times += f" и ещё {len(rems) - 4}"
            lines.append("Напоминания: " + times)
        lines.append("Клик — открыть день")
        return lines

    def update_day_tooltip(self, info, x_root: int, y_root: int) -> None:
        if info is None:
            # Между ячейками есть небольшие промежутки: прячем подсказку
            # с задержкой, чтобы она не мигала при движении по календарю.
            self._tooltip_info = None
            self._cancel_tooltip_after()
            if self._tooltip_hide_after is None:
                self._tooltip_hide_after = self.root.after(
                    200, self._on_tooltip_hide_timer)
            return
        if self._tooltip_hide_after is not None:
            try:
                self.root.after_cancel(self._tooltip_hide_after)
            except tk.TclError:
                pass
            self._tooltip_hide_after = None
        self._tooltip_info = info
        self._tooltip_xy = (x_root, y_root)
        if (self.tooltip is not None
                and self.tooltip.winfo_exists()
                and self.tooltip.winfo_viewable()):
            self._show_day_tooltip()
            return
        if self._tooltip_after is None:
            self._tooltip_after = self.root.after(
                300, self._on_tooltip_timer)

    def _on_tooltip_timer(self) -> None:
        self._tooltip_after = None
        if self._tooltip_info is not None:
            self._show_day_tooltip()

    def _on_tooltip_hide_timer(self) -> None:
        self._tooltip_hide_after = None
        if self._tooltip_info is None:
            self.hide_day_tooltip()

    def _show_day_tooltip(self) -> None:
        info = self._tooltip_info
        if info is None:
            return
        if self.tooltip is None or not self.tooltip.winfo_exists():
            self.tooltip = DayTooltip(self)
        x_root, y_root = self._tooltip_xy
        self.tooltip.show_at(
            self.day_tooltip_lines(info), x_root, y_root)

    def hide_day_tooltip(self) -> None:
        self._tooltip_info = None
        self._cancel_tooltip_after()
        if self._tooltip_hide_after is not None:
            try:
                self.root.after_cancel(self._tooltip_hide_after)
            except tk.TclError:
                pass
            self._tooltip_hide_after = None
        if self.tooltip is not None:
            try:
                self.tooltip.hide()
            except tk.TclError:
                self.tooltip = None

    def _cancel_tooltip_after(self) -> None:
        if self._tooltip_after is not None:
            try:
                self.root.after_cancel(self._tooltip_after)
            except tk.TclError:
                pass
            self._tooltip_after = None

    def flash_status(self, text: str) -> None:
        self._cancel_status_flash()
        self.status_var.set(text)
        self._status_after = self.root.after(
            4000, lambda: self.status_var.set(DEFAULT_STATUS))

    def _cancel_status_flash(self) -> None:
        if self._status_after is not None:
            try:
                self.root.after_cancel(self._status_after)
            except tk.TclError:
                pass
            self._status_after = None

    def open_day(self, d: date) -> None:
        self.hide_day_tooltip()
        if self.day_dialog and self.day_dialog.winfo_exists():
            old = self.day_dialog
            if old.date == d:
                old.lift()
                old.focus_force()
                return
            old._on_close()
            if self.day_dialog is not None:
                return
        self.day_dialog = DayDialog(self, d)

    # ---------- год ----------

    def set_year(self, year: int) -> None:
        if not (1 <= year <= 9999):
            return
        self.hide_day_tooltip()
        self.year = year
        self.year_var.set(str(year))
        self.db.set_setting("year", str(year))
        self._load_data()
        for card in self.cards:
            card.set_year(year)
        self._update_year_summary()
        if self.timesheet_window and self.timesheet_window.winfo_exists():
            self.timesheet_window.set_year(year)
        if self.reminders_window and self.reminders_window.winfo_exists():
            self.reminders_window.refresh()

    def _apply_year(self, show_error: bool) -> None:
        raw = self.year_var.get().strip()
        try:
            year = int(raw)
        except ValueError:
            year = -1
        if not (1 <= year <= 9999):
            if show_error:
                messagebox.showerror(
                    "Год", "Введите год от 1 до 9999.", parent=self.root)
            self.year_var.set(str(self.year))
            return
        self.year_var.set(str(year))
        if year != self.year:
            self.set_year(year)
        self.root.focus_set()

    def _reset_year_entry(self, _event=None):
        self.year_var.set(str(self.year))
        self.root.focus_set()
        return "break"

    def go_today(self) -> None:
        today = date.today()
        self.set_year(today.year)
        self.root.after(60, lambda: self.scroll_to_month(today.month))
        self.flash_status(f"Сегодня: {fmt_date_ru(today, with_weekday=True)}")

    def scroll_to_month(self, month: int) -> None:
        if not self.cards:
            return
        self.inner.update_idletasks()
        total = max(1, self.inner.winfo_height())
        viewport = self.scroll_canvas.winfo_height()
        if total <= viewport + px(12):
            self.scroll_canvas.yview_moveto(0.0)
            return
        y = self.cards[month - 1].winfo_y()
        self.scroll_canvas.yview_moveto(max(0.0, min(1.0, (y - px(8)) / total)))

    def _bind_keys(self) -> None:
        self.root.bind("<Control-t>", lambda _e: self.go_today())
        self.root.bind("<Control-r>", lambda _e: self.open_reminders())
        self.root.bind("<Control-p>", lambda _e: self.open_phonebook())
        self.root.bind("<Control-Shift-T>", lambda _e: self.open_tools("timers"))
        self.root.bind("<Control-comma>", lambda _e: self.open_settings())
        self.root.bind("<Control-plus>", lambda _e: self._zoom_by(10))
        self.root.bind("<Control-equal>", lambda _e: self._zoom_by(10))
        self.root.bind("<Control-KP_Add>", lambda _e: self._zoom_by(10))
        self.root.bind("<Control-minus>", lambda _e: self._zoom_by(-10))
        self.root.bind("<Control-KP_Subtract>", lambda _e: self._zoom_by(-10))
        self.root.bind("<F1>", lambda _e: self.open_help())
        self.root.bind("<Left>", lambda e: self._on_arrow(e, -1))
        self.root.bind("<Right>", lambda e: self._on_arrow(e, 1))

    def _on_arrow(self, event: tk.Event, delta: int):
        widget = self.root.focus_get()
        if isinstance(widget, (tk.Entry, tk.Text, ttk.Entry,
                               ttk.Combobox, ttk.Treeview)):
            return None
        self.set_year(self.year + delta)
        return "break"

    # ---------- окна ----------

    def open_timesheet(self) -> None:
        if self.timesheet_window and self.timesheet_window.winfo_exists():
            self.timesheet_window.lift()
            self.timesheet_window.focus_force()
            return
        self.timesheet_window = TimesheetWindow(self)

    def open_reminders(self) -> None:
        if self.reminders_window and self.reminders_window.winfo_exists():
            self.reminders_window.lift()
            self.reminders_window.focus_force()
            return
        self.reminders_window = RemindersWindow(self)

    def open_phonebook(self) -> None:
        self._ensure_visible()
        if self.phonebook_window and self.phonebook_window.winfo_exists():
            self.phonebook_window.lift()
            self.phonebook_window.focus_force()
            return
        self.phonebook_window = PhonebookWindow(self)

    def open_tools(self, tab: str = "timers") -> None:
        self._ensure_visible()
        if self.tools_window and self.tools_window.winfo_exists():
            if tab == "uptime":
                self.tools_window.nb.select(2)
            elif tab == "stopwatch":
                self.tools_window.nb.select(0)
            else:
                self.tools_window.nb.select(1)
            self.tools_window.lift()
            self.tools_window.focus_force()
            self.tools_window.refresh_all()
            return
        self.tools_window = ToolsWindow(self, tab)

    def open_settings(self) -> None:
        if self.settings_window and self.settings_window.winfo_exists():
            self.settings_window.lift()
            self.settings_window.focus_force()
            return
        self.settings_window = SettingsWindow(self)

    def _about(self) -> None:
        messagebox.showinfo(
            "О программе",
            f"{APP_TITLE} {APP_VERSION}\n\n"
            "Вечный календарь, заметки, напоминания, табель,\n"
            "телефонная книга, таймеры и статистика компьютера.\n\n"
            f"Данные: {data_dir()}",
            parent=self.root,
        )

    def set_close_to_tray(self, value: bool) -> None:
        self.close_to_tray = bool(value)
        self.db.set_setting("close_to_tray", "1" if value else "0")
        try:
            self._tray_menu_var.set(bool(value))
        except Exception:  # noqa: BLE001
            pass

    def _zoom_by(self, delta: int) -> None:
        percent = int(round(USER_SCALE * 100)) + delta
        self.apply_ui_scale(percent)

    def apply_ui_scale(self, percent: int) -> None:
        global USER_SCALE, SCALE
        percent = max(70, min(200, int(percent)))
        USER_SCALE = percent / 100
        SCALE = DPI_SCALE * USER_SCALE
        self.db.set_setting("ui_scale", str(percent))
        self._rebuild_ui()
        self.flash_status(f"Масштаб интерфейса: {percent}%")

    def _rebuild_ui(self) -> None:
        """Перестраивает главное окно (используется после смены темы/масштаба)."""
        self.hide_day_tooltip()
        if self.tooltip is not None:
            try:
                self.tooltip.destroy()
            except tk.TclError:
                pass
            self.tooltip = None
        for child in list(self.root.winfo_children()):
            if isinstance(child, tk.Toplevel):
                continue
            child.destroy()
        self.cards = []
        self.columns = 0
        self.f = build_fonts(self.root)
        self._setup_styles()
        self._build_ui()
        self._load_data()
        self._redraw_all()
        self._update_year_summary()
        sw, sh = self.root.winfo_screenwidth(), self.root.winfo_screenheight()
        min_w = min(px(700), 900, sw - px(40))
        min_h = min(px(500), 640, sh - px(100))
        self.root.minsize(max(640, min_w), max(480, min_h))

    def apply_theme(self, name: str) -> None:
        """Переключает цветовую тему и перестраивает интерфейс."""
        self.theme = set_active_theme(name)
        self.db.set_setting("theme", name)
        self._rebuild_ui()
        try:
            if self.tray and self.tray.available:
                self.tray.refresh_menu()
                self.tray.refresh_image()
        except Exception:  # noqa: BLE001
            pass
        self.flash_status(f"Тема: {theme_display(name)}")

    # ---------- трей ----------

    def refresh_tray_menu(self) -> None:
        try:
            self.tray.refresh_menu()
        except Exception:  # noqa: BLE001
            pass

    def update_tray(self) -> None:
        if not self.tray or not self.tray.available:
            return
        lines = []
        for item in self.tools.timers:
            if item.running:
                line = f"{item.title}: {fmt_clock(item.remaining)}"
                if item.note.strip():
                    line += f" — {item.note.strip()}"
                lines.append(line)
            elif item.state == "paused":
                lines.append(f"{item.title}: пауза {fmt_clock(item.remaining)}")
        hidden = self.root.state() == "withdrawn"
        self.tray.update_timers(lines[:4], hidden=hidden)

    def persist_timers(self) -> None:
        try:
            self.db.set_setting("timers_state", self.tools.to_json())
        except Exception:  # noqa: BLE001
            pass

    def _poll_tray(self) -> None:
        if self._closing:
            return
        try:
            while True:
                action, arg = self.tray.queue.get_nowait()
                if action == "show":
                    self._ensure_visible()
                elif action == "phonebook":
                    self._ensure_visible()
                    self.open_phonebook()
                elif action == "tools":
                    self._ensure_visible()
                    self.open_tools(arg or "timers")
                elif action == "exit":
                    self.quit_app()
                    return
        except queue.Empty:
            pass
        except Exception:  # noqa: BLE001
            pass
        self._tray_after = self.root.after(300, self._poll_tray)

    def _ensure_visible(self) -> bool:
        was_hidden = self.root.state() == "withdrawn"
        try:
            if self.root.state() in ("withdrawn", "iconic"):
                self.root.deiconify()
            self.root.lift()
            self.root.focus_force()
        except tk.TclError:
            pass
        return was_hidden

    def _start_minimized_mode(self) -> None:
        if self._closing:
            return
        if self.tray and self.tray.available:
            self._hide_to_tray(notify=True)
        else:
            self.flash_status("Трей недоступен — окно открыто обычным образом.")

    def _hide_to_tray(self, notify: bool = False) -> None:
        self.hide_day_tooltip()
        self.root.withdraw()
        self.update_tray()
        if notify and not self._tray_hint_shown:
            self._tray_hint_shown = True
            self.tray.notify(
                "Приложение продолжает работать. Двойной щелчок по значку "
                "откроет календарь.",
                "Свёрнуто в трей",
            )

    def open_help(self) -> None:
        if self.help_window and self.help_window.winfo_exists():
            self.help_window.lift()
            self.help_window.focus_force()
            return
        self.help_window = HelpWindow(self)

    # ---------- напоминания ----------

    def _startup(self) -> None:
        if self._closing:
            return
        today = date.today()
        if self.year == today.year:
            self.scroll_to_month(today.month)
        self._reminder_after = self.root.after(1200, self._check_reminders)

    def _tool_tick(self) -> None:
        if self._closing:
            return
        finished = self.tools.tick()
        if finished:
            self.persist_timers()
            self.refresh_tray_menu()
            for item in finished:
                self._notify_timer_done(item)
            if self.tools_window and self.tools_window.winfo_exists():
                self.tools_window.refresh_timers()
            self.update_tray()

        now = time.time()
        second = int(now)
        if second != self._last_tray_second:
            self._last_tray_second = second
            self.update_tray()
            if self.tools_window and self.tools_window.winfo_exists():
                self.tools_window.refresh_timers()
                try:
                    if self.tools_window.nb.index("current") == 2:
                        self.tools_window.refresh_uptime()
                except tk.TclError:
                    pass
        if now - self._last_uptime_check >= 30:
            self._update_max_uptime()
        if self.tools_window and self.tools_window.winfo_exists():
            try:
                if self.tools_window.nb.index("current") == 0:
                    self.tools_window.refresh_stopwatch()
            except tk.TclError:
                pass
        self._tool_after = self.root.after(200, self._tool_tick)

    def _notify_timer_done(self, item: TimerItem) -> None:
        text = f"Таймер завершён: {item.title}"
        if item.note.strip():
            text += f" ({item.note.strip()})"
        self.flash_status(text)
        try:
            import winsound
            winsound.MessageBeep(winsound.MB_ICONEXCLAMATION)
        except Exception:  # noqa: BLE001
            pass
        if self.tray and self.tray.available:
            self.tray.notify(text, "Таймер")

    def _update_max_uptime(self) -> None:
        self._last_uptime_check = time.time()
        try:
            up = uptime_seconds()
        except Exception:  # noqa: BLE001
            return
        if up > self.max_uptime:
            self.max_uptime = up
            try:
                self.db.set_setting("max_uptime", f"{up:.0f}")
            except Exception:  # noqa: BLE001
                pass

    def _on_root_configure(self, event: tk.Event) -> None:
        if event.widget is not self.root:
            return
        if self._closing:
            return
        if self._geom_after is not None:
            try:
                self.root.after_cancel(self._geom_after)
            except tk.TclError:
                pass
        self._geom_after = self.root.after(800, self._save_main_geometry)

    def _save_main_geometry(self) -> None:
        self._geom_after = None
        if self._closing:
            return
        try:
            if self.root.state() == "normal":
                self.db.set_setting("geometry", self.root.geometry())
        except Exception:  # noqa: BLE001
            pass

    def _check_reminders(self) -> None:
        if self._closing:
            return
        now = datetime.now()
        for item in list(self._snoozes):
            when, reminder = item
            if now >= when:
                self._snoozes.remove(item)
                self._queue_popup(reminder, now)
        try:
            due = self.db.due_reminders(now)
        except Exception:
            due = []
        for occurrence, reminder in due:
            try:
                self.db.mark_fired(reminder.id, occurrence)
            except Exception:
                pass
            self._queue_popup(reminder, occurrence)
        self._reminder_after = self.root.after(15000, self._check_reminders)

    def _queue_popup(self, reminder: Reminder, occurrence: datetime) -> None:
        self._popup_queue.append((reminder, occurrence))
        self._show_next_popup()

    def _schedule_next_popup(self, delay: int = 200) -> None:
        if self._closing:
            return
        if self._popup_after is not None:
            try:
                self.root.after_cancel(self._popup_after)
            except tk.TclError:
                pass
        self._popup_after = self.root.after(delay, self._show_next_popup)

    def _show_next_popup(self) -> None:
        self._popup_after = None
        if self._closing or self._popup is not None:
            return
        if self.day_dialog and self.day_dialog.winfo_exists():
            return
        if not self._popup_queue:
            return
        if self.root.state() == "withdrawn":
            self._ensure_visible()
        reminder, occurrence = self._popup_queue.pop(0)
        try:
            self._popup = ReminderPopup(
                self, reminder, occurrence, len(self._popup_queue))
        except Exception:
            self._popup = None
            self._schedule_next_popup(1000)

    def _popup_closed(self) -> None:
        self._popup = None
        if not self._closing:
            self._schedule_next_popup(200)

    def snooze_reminder(self, reminder: Reminder) -> None:
        self._snoozes.append(
            (datetime.now() + timedelta(minutes=10), reminder))
        text = reminder.text.replace("\n", " ")
        if len(text) > 60:
            text = text[:60] + "…"
        self.flash_status(f"Напоминание отложено на 10 минут: {text}")

    # ---------- завершение ----------

    def _on_close(self) -> None:
        if self._closing:
            return
        if (self.close_to_tray and self.tray and self.tray.available):
            self._hide_to_tray(notify=True)
            return
        self.quit_app()

    def quit_app(self) -> None:
        if self._closing:
            return
        self._closing = True
        self.hide_day_tooltip()
        for after_id in (self._reminder_after, self._status_after,
                         self._tool_after, self._tray_after,
                         self._geom_after, self._popup_after):
            if after_id:
                try:
                    self.root.after_cancel(after_id)
                except tk.TclError:
                    pass
        try:
            if self.root.state() == "normal":
                self.db.set_setting("geometry", self.root.geometry())
        except Exception:  # noqa: BLE001
            pass
        self.persist_timers()
        self._update_max_uptime()
        try:
            ended = datetime.now()
            duration = max(0, int((ended - self.session_started).total_seconds()))
            self.db.end_session(self.session_id, ended, duration)
        except Exception:  # noqa: BLE001
            pass
        try:
            self.db.close()
        except Exception:  # noqa: BLE001
            pass
        try:
            self.tray.stop()
        except Exception:  # noqa: BLE001
            pass
        self.root.destroy()


def run_selftest() -> int:
    """Проверка сборки: пишет отчёт рядом с exe и завершается."""
    import traceback
    lines = [f"version={APP_VERSION}"]
    ok = True
    try:
        from phonebook import export_vcards, parse_vcards
        sample = (
            "BEGIN:VCARD\r\nVERSION:2.1\r\n"
            "FN;CHARSET=UTF-8;ENCODING=QUOTED-PRINTABLE:=D0=98=D0=B2=D0=B0=D0=BD\r\n"
            "TEL;CELL:+7 900 000-00-00\r\nEND:VCARD\r\n"
        )
        contacts = parse_vcards(sample)
        assert contacts and contacts[0].name == "Иван"
        assert "+7 900 000-00-00" in contacts[0].phones
        assert "BEGIN:VCARD" in export_vcards(contacts)
        lines.append("vcard=ok")
    except Exception as exc:  # noqa: BLE001
        ok = False
        lines.append("vcard=fail: " + repr(exc))
    try:
        import timetools
        tools = timetools.TimeTools()
        timer = tools.add_timer("Тест", "пометка", 90)
        tools.start(timer.id)
        assert tools.find(timer.id).running
        lines.append("timers=ok")
    except Exception as exc:  # noqa: BLE001
        ok = False
        lines.append("timers=fail: " + repr(exc))
    for module in ("pystray", "PIL", "PIL.ImageDraw", "winreg", "sqlite3"):
        try:
            __import__(module)
            lines.append(f"import {module}=ok")
        except Exception as exc:  # noqa: BLE001
            ok = False
            lines.append(f"import {module}=fail: {exc!r}")
    try:
        db = Database(data_dir() / "selftest.db")
        db.set_setting("selftest", "1")
        assert db.get_setting("selftest") == "1"
        db.close()
        (data_dir() / "selftest.db").unlink(missing_ok=True)
        lines.append("database=ok")
    except Exception as exc:  # noqa: BLE001
        ok = False
        lines.append("database=fail: " + repr(exc))
    lines.append("data_dir=" + str(data_dir()))
    lines.append("frozen=" + str(getattr(sys, "frozen", False)))
    try:
        import tkinter as tk
        root = tk.Tk()
        root.withdraw()
        root.update()
        root.destroy()
        lines.append("tk=ok")
    except Exception as exc:  # noqa: BLE001
        ok = False
        lines.append("tk=fail: " + repr(exc))
    lines.append("RESULT=" + ("OK" if ok else "FAILED"))
    try:
        (data_dir() / "selftest.txt").write_text(
            "\n".join(lines), encoding="utf-8")
    except OSError:
        pass
    return 0 if ok else 1


def main() -> None:
    global DPI_SCALE, SCALE, USER_SCALE
    if "--selftest" in sys.argv:
        raise SystemExit(run_selftest())
    if sys.platform == "win32":
        try:
            import ctypes
            ctypes.windll.shcore.SetProcessDpiAwareness(1)
        except Exception:
            pass
    root = tk.Tk()
    try:
        icon = resource_path("app.ico")
        if icon.exists():
            root.iconbitmap(default=str(icon))
    except Exception:  # noqa: BLE001
        pass
    try:
        dpi = root.winfo_fpixels("1i")
        root.tk.call("tk", "scaling", dpi / 72.0)
        DPI_SCALE = max(1.0, min(2.0, dpi / 96.0))
    except Exception:
        DPI_SCALE = 1.0
    SCALE = DPI_SCALE * USER_SCALE
    start_minimized = "--minimized" in sys.argv
    try:
        CalendarApp(root, start_minimized=start_minimized)
        root.mainloop()
    except Exception:
        import traceback
        try:
            (data_dir() / "error.log").write_text(
                traceback.format_exc(), encoding="utf-8")
        except OSError:
            pass
        raise


if __name__ == "__main__":
    main()
