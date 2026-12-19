"""Производственный календарь РФ и расчёт табеля рабочего времени.

Официальные данные встроены для 2011-2027 гг. (см. holiday_data.py).
Для остальных лет применяется автоматический расчёт по ТК РФ:
праздничные дни, перенос выходных с субботы/воскресенья на понедельник
и сокращение рабочего дня на 1 час перед праздником.
"""

from __future__ import annotations

import calendar
from dataclasses import dataclass
from datetime import date, timedelta
from functools import lru_cache

from holiday_data import OFFICIAL

MONTHS_NOM = [
    "Январь", "Февраль", "Март", "Апрель", "Май", "Июнь",
    "Июль", "Август", "Сентябрь", "Октябрь", "Ноябрь", "Декабрь",
]
MONTHS_GEN = [
    "января", "февраля", "марта", "апреля", "мая", "июня",
    "июля", "августа", "сентября", "октября", "ноября", "декабря",
]
WEEKDAYS_SHORT = ["Пн", "Вт", "Ср", "Чт", "Пт", "Сб", "Вс"]
WEEKDAYS_FULL = [
    "понедельник", "вторник", "среда", "четверг",
    "пятница", "суббота", "воскресенье",
]

# Праздничные дни по статье 112 ТК РФ.
BASE_HOLIDAYS: dict[tuple[int, int], str] = {
    (1, 1): "Новый год",
    (1, 2): "Новогодние каникулы",
    (1, 3): "Новогодние каникулы",
    (1, 4): "Новогодние каникулы",
    (1, 5): "Новогодние каникулы",
    (1, 6): "Новогодние каникулы",
    (1, 7): "Рождество Христово",
    (1, 8): "Новогодние каникулы",
    (2, 23): "День защитника Отечества",
    (3, 8): "Международный женский день",
    (5, 1): "Праздник Весны и Труда",
    (5, 9): "День Победы",
    (6, 12): "День России",
    (11, 4): "День народного единства",
}

_JAN_BLOCK = {(1, d) for d in range(1, 9)}


def is_base_holiday(d: date) -> bool:
    return (d.month, d.day) in BASE_HOLIDAYS


def holiday_name(d: date) -> str | None:
    return BASE_HOLIDAYS.get((d.month, d.day))


@lru_cache(maxsize=None)
def _fallback_codes(year: int) -> str:
    """Приближённый календарь для лет без официальных данных."""
    days_in_year = 366 if calendar.isleap(year) else 365
    start = date(year, 1, 1)
    codes = ["0"] * days_in_year
    off: set[date] = set()

    def idx(d: date) -> int:
        return (d - start).days

    # Суббота и воскресенье — выходные.
    for i in range(days_in_year):
        d = start + timedelta(days=i)
        if d.weekday() >= 5:
            off.add(d)

    # Новогодние каникулы и остальные праздники.
    for month, day in BASE_HOLIDAYS:
        off.add(date(year, month, day))

    # Перенос выходного дня, совпавшего с субботой/воскресеньем,
    # на следующий рабочий день (кроме новогодних каникул).
    for month, day in BASE_HOLIDAYS:
        if (month, day) in _JAN_BLOCK:
            continue
        d = date(year, month, day)
        if d.weekday() >= 5:
            try:
                nxt = d + timedelta(days=1)
            except OverflowError:
                continue
            while nxt in off or nxt.weekday() >= 5:
                try:
                    nxt += timedelta(days=1)
                except OverflowError:
                    break
            off.add(nxt)

    for d in off:
        if start <= d <= date(year, 12, 31):
            codes[idx(d)] = "1"

    # Сокращение рабочего дня на 1 час перед праздником.
    # Праздник должен идти непосредственно следующим календарным днём.
    for i in range(days_in_year):
        d = start + timedelta(days=i)
        if codes[i] == "1":
            continue
        try:
            nxt = d + timedelta(days=1)
        except OverflowError:
            continue
        if is_base_holiday(nxt) or (d.month == 12 and d.day == 31):
            codes[i] = "2"

    return "".join(codes)


@lru_cache(maxsize=None)
def _codes_for_year(year: int) -> str:
    return OFFICIAL.get(year) or _fallback_codes(year)


@dataclass(frozen=True)
class DayInfo:
    date: date
    code: str  # "0" рабочий, "1" нерабочий, "2" сокращённый

    @property
    def is_working(self) -> bool:
        return self.code != "1"

    @property
    def shortened(self) -> bool:
        return self.code == "2"

    @property
    def is_weekend(self) -> bool:
        return self.date.weekday() >= 5

    @property
    def is_holiday(self) -> bool:
        return is_base_holiday(self.date)

    @property
    def is_transfer(self) -> bool:
        """Нерабочий будний день — перенос выходного."""
        return not self.is_working and not self.is_weekend and not self.is_holiday

    @property
    def holiday_name(self) -> str | None:
        return holiday_name(self.date)

    @property
    def hours(self) -> float:
        if not self.is_working:
            return 0.0
        return 7.0 if self.shortened else 8.0

    @property
    def hours36(self) -> float:
        if not self.is_working:
            return 0.0
        return 6.2 if self.shortened else 7.2

    @property
    def hours24(self) -> float:
        if not self.is_working:
            return 0.0
        return 3.8 if self.shortened else 4.8

    @property
    def status_text(self) -> str:
        if self.is_holiday:
            return self.holiday_name or "Праздник"
        if not self.is_working:
            if self.is_weekend:
                return "Выходной"
            return "Выходной (перенос)"
        if self.shortened:
            if self.is_weekend:
                return "Рабочий день (перенос, сокращённый)"
            return "Рабочий день (сокращённый)"
        if self.is_weekend:
            return "Рабочий день (перенос)"
        return "Рабочий день"

    @property
    def short_status(self) -> str:
        """Короткий статус для таблицы табеля."""
        if self.is_holiday:
            return "Праздник"
        if not self.is_working:
            return "Выходной"
        if self.is_weekend:
            return "Рабочий (перенос)"
        if self.shortened:
            return "Рабочий (сокр.)"
        return "Рабочий"


@dataclass(frozen=True)
class MonthStats:
    year: int
    month: int
    calendar_days: int
    working_days: int
    off_days: int
    holidays: int
    shortened_days: int
    hours40: float
    hours36: float
    hours24: float

    @property
    def title(self) -> str:
        return f"{MONTHS_NOM[self.month - 1]} {self.year}"


@dataclass(frozen=True)
class YearStats:
    year: int
    calendar_days: int
    working_days: int
    off_days: int
    holidays: int
    shortened_days: int
    hours40: float
    hours36: float
    hours24: float


def day_info(d: date) -> DayInfo:
    code = _codes_for_year(d.year)[d.timetuple().tm_yday - 1]
    return DayInfo(d, code)


def month_days(year: int, month: int) -> list[DayInfo]:
    _, n = calendar.monthrange(year, month)
    return [day_info(date(year, month, d)) for d in range(1, n + 1)]


def month_stats(year: int, month: int) -> MonthStats:
    days = month_days(year, month)
    working = sum(1 for d in days if d.is_working)
    shortened = sum(1 for d in days if d.shortened)
    holidays = sum(1 for d in days if d.is_holiday)
    return MonthStats(
        year=year,
        month=month,
        calendar_days=len(days),
        working_days=working,
        off_days=len(days) - working,
        holidays=holidays,
        shortened_days=shortened,
        hours40=working * 8 - shortened,
        hours36=round(working * 7.2 - shortened, 1),
        hours24=round(working * 4.8 - shortened, 1),
    )


def year_stats(year: int) -> YearStats:
    months = [month_stats(year, m) for m in range(1, 13)]
    return YearStats(
        year=year,
        calendar_days=sum(m.calendar_days for m in months),
        working_days=sum(m.working_days for m in months),
        off_days=sum(m.off_days for m in months),
        holidays=sum(m.holidays for m in months),
        shortened_days=sum(m.shortened_days for m in months),
        hours40=sum(m.hours40 for m in months),
        hours36=round(sum(m.hours36 for m in months), 1),
        hours24=round(sum(m.hours24 for m in months), 1),
    )


def fmt_hours(value: float) -> str:
    """1972.0 -> '1972', 1774.4 -> '1774,4'."""
    if abs(value - round(value)) < 0.05:
        return str(int(round(value)))
    return f"{value:.1f}".replace(".", ",")


def fmt_date_ru(d: date, with_weekday: bool = False) -> str:
    text = f"{d.day} {MONTHS_GEN[d.month - 1]} {d.year}"
    if with_weekday:
        text += f", {WEEKDAYS_FULL[d.weekday()]}"
    return text


def month_grid(year: int, month: int) -> list[list[DayInfo | None]]:
    """Сетка 6 недель x 7 дней (Пн-Вс) с датами соседних месяцев как None."""
    weeks = calendar.Calendar(firstweekday=0).monthdayscalendar(year, month)
    result: list[list[DayInfo | None]] = []
    for week in weeks:
        row: list[DayInfo | None] = []
        for day in week:
            row.append(day_info(date(year, month, day)) if day else None)
        result.append(row)
    while len(result) < 6:
        result.append([None] * 7)
    return result[:6]


def year_has_official_data(year: int) -> bool:
    return year in OFFICIAL
