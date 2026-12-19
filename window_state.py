"""Сохранение положения и размеров окон."""

from __future__ import annotations

import re
import tkinter as tk

GEOMETRY_RE = re.compile(r"(\d+)x(\d+)([+-]\d+)([+-]\d+)")


def save_geometry(window: tk.Toplevel | tk.Tk, db, key: str) -> None:
    try:
        if not window.winfo_exists() or window.state() != "normal":
            return
        db.set_setting("geom_" + key, window.geometry())
    except Exception:  # noqa: BLE001
        pass


def restore_geometry(window: tk.Toplevel | tk.Tk, db, key: str,
                     width: int, height: int,
                     min_width: int = 400, min_height: int = 300) -> bool:
    """Восстанавливает геометрию или ставит окно по центру родителя."""
    sw, sh = window.winfo_screenwidth(), window.winfo_screenheight()
    raw = db.get_setting("geom_" + key, "")
    match = GEOMETRY_RE.fullmatch(raw.strip())
    if match:
        w, h, x, y = map(int, match.groups())
        if w >= min_width and h >= min_height:
            w = min(w, sw - 20)
            h = min(h, sh - 60)
            x = max(-w + 120, min(x, sw - 120))
            y = max(0, min(y, sh - 90))
            window.geometry(f"{w}x{h}+{x}+{y}")
            return True

    w = min(max(width, min_width), sw - 20)
    h = min(max(height, min_height), sh - 60)
    try:
        parent = window.master
        px = parent.winfo_rootx()
        py = parent.winfo_rooty()
        pw = parent.winfo_width()
        ph = parent.winfo_height()
        x = px + (pw - w) // 2
        y = py + (ph - h) // 3
    except (tk.TclError, AttributeError):
        x = (sw - w) // 2
        y = (sh - h) // 3
    x = max(10, min(x, sw - w - 10))
    y = max(10, min(y, sh - h - 40))
    window.geometry(f"{w}x{h}+{x}+{y}")
    return False


def track_geometry(window: tk.Toplevel | tk.Tk, db, key: str) -> None:
    """Автосохранение геометрии после изменения размера/перемещения."""
    state = {"after": None}

    def save() -> None:
        state["after"] = None
        save_geometry(window, db, key)

    def on_configure(event: tk.Event) -> None:
        if event.widget is not window:
            return
        if state["after"] is not None:
            try:
                window.after_cancel(state["after"])
            except tk.TclError:
                pass
        try:
            state["after"] = window.after(700, save)
        except tk.TclError:
            pass

    def on_destroy(event: tk.Event) -> None:
        if event.widget is not window:
            return
        if state["after"] is not None:
            try:
                window.after_cancel(state["after"])
            except tk.TclError:
                pass
            state["after"] = None

    window.bind("<Configure>", on_configure, add="+")
    window.bind("<Destroy>", on_destroy, add="+")
