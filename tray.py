"""Значок в системном трее и меню приложения."""

from __future__ import annotations

import queue
import sys


class TrayController:
    def __init__(self, app):
        self.app = app
        self.queue: queue.Queue[tuple[str, str]] = queue.Queue()
        self.icon = None
        self.available = False
        self._menu_signature: tuple = ()
        self._notified = False
        self._start()

    # ---------- инициализация ----------

    def _make_image(self):
        from PIL import Image, ImageDraw
        from calendar_app import ACCENT, ACCENT_DARK, ACCENT_SOFT
        image = Image.new("RGBA", (64, 64), (0, 0, 0, 0))
        draw = ImageDraw.Draw(image)
        draw.rounded_rectangle((2, 2, 62, 62), radius=14, fill=ACCENT)
        draw.rounded_rectangle((12, 14, 52, 54), radius=6, fill="#ffffff")
        draw.rectangle((12, 14, 52, 24), fill=ACCENT_SOFT)
        draw.rectangle((20, 9, 24, 19), fill="#ffffff")
        draw.rectangle((40, 9, 44, 19), fill="#ffffff")
        for x in (20, 32, 44):
            for y in (31, 41):
                draw.ellipse((x - 2, y - 2, x + 2, y + 2), fill=ACCENT_DARK)
        return image

    def _start(self) -> None:
        try:
            import pystray
        except Exception:  # noqa: BLE001
            return
        try:
            image = self._make_image()
            self.icon = pystray.Icon(
                "perpetual_calendar", image, "Вечный календарь",
                menu=self._build_menu(),
            )
            self.icon.run_detached()
            self.available = True
        except Exception:  # noqa: BLE001
            self.icon = None
            self.available = False

    # ---------- меню ----------

    def _send(self, action: str, arg: str = "") -> None:
        self.queue.put((action, arg))

    def _timer_label(self, timer_id: int) -> str:
        try:
            item = self.app.tools.find(timer_id)
        except Exception:  # noqa: BLE001
            item = None
        if item is None:
            return "Таймер"
        if item.running or item.state == "paused":
            from timetools import fmt_clock
            text = f"{item.title}: {fmt_clock(item.remaining)}"
            if item.note.strip():
                text += f" — {item.note.strip()[:28]}"
            return text
        return f"{item.title}: {item.status_text()}"

    def _build_menu(self):
        import pystray
        items = [
            pystray.MenuItem(
                "Открыть календарь",
                lambda *_: self._send("show"),
                default=True,
            ),
            pystray.MenuItem(
                "Телефонная книга", lambda *_: self._send("phonebook")),
            pystray.MenuItem(
                "Таймеры и секундомер", lambda *_: self._send("tools", "timers")),
            pystray.MenuItem(
                "Статистика компьютера", lambda *_: self._send("tools", "uptime")),
        ]
        timers = list(getattr(self.app.tools, "timers", []))
        if timers:
            items.append(pystray.Menu.SEPARATOR)
            submenu = []
            for timer in timers:
                submenu.append(pystray.MenuItem(
                    lambda item, tid=timer.id: self._timer_label(tid),
                    lambda *_, tid=timer.id: self._send("tools", "timers"),
                ))
            items.append(pystray.MenuItem("Таймеры", pystray.Menu(*submenu)))
        items.append(pystray.Menu.SEPARATOR)
        items.append(pystray.MenuItem("Выход", lambda *_: self._send("exit")))
        return pystray.Menu(*items)

    def refresh_menu(self) -> None:
        if not self.available or self.icon is None:
            return
        signature = tuple(
            (t.id, t.name, t.note) for t in getattr(self.app.tools, "timers", [])
        )
        if signature == self._menu_signature:
            return
        self._menu_signature = signature
        try:
            self.icon.menu = self._build_menu()
        except Exception:  # noqa: BLE001
            pass

    def refresh_image(self) -> None:
        """Пересоздаёт значок трея с цветами текущей темы."""
        if not self.available or self.icon is None:
            return
        try:
            self.icon.stop()
        except Exception:  # noqa: BLE001
            pass
        self.icon = None
        self.available = False
        self._start()

    # ---------- обновление ----------

    def update_timers(self, lines: list[str], hidden: bool = False) -> None:
        if not self.available or self.icon is None:
            return
        title = "Вечный календарь"
        if lines:
            title += "\n" + "\n".join(lines)
        elif hidden:
            title += "\nСвёрнуто в трей"
        title = title[:127]
        try:
            self.icon.title = title
            self.icon.update_menu()
        except Exception:  # noqa: BLE001
            pass

    def notify(self, message: str, title: str = "Вечный календарь") -> None:
        if not self.available or self.icon is None:
            return
        try:
            self.icon.notify(message, title)
            self._notified = True
        except Exception:  # noqa: BLE001
            pass

    def stop(self) -> None:
        if self.icon is not None:
            try:
                self.icon.stop()
            except Exception:  # noqa: BLE001
                pass
