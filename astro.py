"""Астрономические расчёты для «Вечного календаря».

Чистый Python без внешних зависимостей: солнце (формулы NOAA), Луна
(упрощённые элементы Шлайтера с возмущениями), восход/закат и лунные дни
по местному времени выбранного места (с учётом часового пояса и летнего
времени через zoneinfo).
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta, timezone
from functools import lru_cache

try:
    from zoneinfo import ZoneInfo
except Exception:  # pragma: no cover - очень старый Python
    ZoneInfo = None  # type: ignore

RAD = math.pi / 180.0
DEG = 180.0 / math.pi
SYNODIC_MONTH = 29.530588853
SUN_HORIZON = -0.833  # видимый верхний край солнца с рефракцией
MOON_HORIZON = 0.125  # центр Луны с учётом рефракции и параллакса

PHASE_NAMES = (
    "Новолуние",
    "Растущий серп",
    "Первая четверть",
    "Растущая Луна",
    "Полнолуние",
    "Убывающая Луна",
    "Последняя четверть",
    "Убывающий серп",
)

ZODIAC_NAMES = (
    "Овен", "Телец", "Близнецы", "Рак", "Лев", "Дева",
    "Весы", "Скорпион", "Стрелец", "Козерог", "Водолей", "Рыбы",
)
ZODIAC_SIGNS = ("♈", "♉", "♊", "♋", "♌", "♍", "♎", "♏", "♐", "♑", "♒", "♓")


# ---------- место ----------


@dataclass(frozen=True)
class Location:
    """Место расчёта восхода/заката и Луны."""

    title: str
    lat: float
    lon: float
    tz_name: str = ""
    utc_offset_min: int = 0
    country: str = ""
    city: str = ""
    region: str = ""
    custom: bool = False

    def tzinfo(self):
        if self.tz_name and ZoneInfo is not None:
            try:
                return ZoneInfo(self.tz_name)
            except Exception:  # noqa: BLE001
                pass
        return timezone(timedelta(minutes=int(self.utc_offset_min)))

    def offset_minutes(self, local_dt: datetime) -> int:
        """Смещение от UTC (в минутах) для местного времени."""
        try:
            tz = self.tzinfo()
            aware = local_dt.replace(tzinfo=tz)
            off = tz.utcoffset(aware)
            if off is not None:
                return int(round(off.total_seconds() / 60))
        except Exception:  # noqa: BLE001
            pass
        return int(self.utc_offset_min)

    def to_jd(self, local_dt: datetime) -> float:
        """Местное время (naive) -> юлианская дата UTC."""
        try:
            tz = self.tzinfo()
            aware = local_dt.replace(tzinfo=tz)
            utc = aware.astimezone(timezone.utc).replace(tzinfo=None)
            return jd_from_datetime(utc)
        except Exception:  # noqa: BLE001
            pass
        try:
            return (jd_from_datetime(local_dt)
                    - int(self.utc_offset_min) / 1440.0)
        except Exception:  # noqa: BLE001
            return jd_from_datetime(local_dt)

    def local_coords_text(self) -> str:
        ns = "с.ш." if self.lat >= 0 else "ю.ш."
        ew = "в.д." if self.lon >= 0 else "з.д."
        return f"{abs(self.lat):.4f}° {ns}, {abs(self.lon):.4f}° {ew}"


DEFAULT_LOCATION = Location(
    title="Москва, Россия",
    lat=55.752, lon=37.6178,
    tz_name="Europe/Moscow", utc_offset_min=180,
    country="RU", city="Москва", region="Москва",
)


# ---------- юлианская дата ----------


def jd_from_datetime(dt: datetime) -> float:
    """Юлианская дата для наивного UTC datetime (григорианский календарь)."""
    y, m = dt.year, dt.month
    day = dt.day + (
        dt.hour + (dt.minute + (dt.second + dt.microsecond / 1e6) / 60.0) / 60.0
    ) / 24.0
    if m <= 2:
        y -= 1
        m += 12
    a = y // 100
    if dt.year > 1582 or (dt.year == 1582 and (dt.month, dt.day) >= (10, 15)):
        b = 2 - a + a // 4
    else:
        b = 0
    return (math.floor(365.25 * (y + 4716))
            + math.floor(30.6001 * (m + 1)) + day + b - 1524.5)


def _jd_at_utc(y: int, m: int, d: int, hour: float) -> float:
    """Быстрая юлианская дата по дате и часу UTC."""
    yy, mm = y, m
    if mm <= 2:
        yy -= 1
        mm += 12
    a = yy // 100
    b = 2 - a + a // 4 if (y > 1582 or (y == 1582 and (m, d) >= (10, 15))) else 0
    return (math.floor(365.25 * (yy + 4716))
            + math.floor(30.6001 * (mm + 1)) + d + hour / 24.0 + b - 1524.5)


def _jd_day(d: date) -> float:
    return _jd_at_utc(d.year, d.month, d.day, 0.0)


def _jd_to_datetime_utc(jd: float) -> datetime:
    """Юлианская дата (UTC) -> наивный datetime UTC."""
    z = math.floor(jd + 0.5)
    f = jd + 0.5 - z
    if z < 2299161:
        a = z
    else:
        alpha = math.floor((z - 1867216.25) / 36524.25)
        a = z + 1 + alpha - math.floor(alpha / 4)
    b = a + 1524
    c = math.floor((b - 122.1) / 365.25)
    dd = math.floor(365.25 * c)
    e = math.floor((b - dd) / 30.6001)
    day_f = b - dd - math.floor(30.6001 * e) + f
    day = int(math.floor(day_f))
    frac = day_f - day
    month = e - 1 if e < 14 else e - 13
    year = c - 4716 if month > 2 else c - 4715
    secs = int(round(frac * 86400.0))
    return datetime(year, month, 1) + timedelta(days=day - 1, seconds=secs)


# ---------- солнце ----------


@dataclass(frozen=True)
class SunInfo:
    sunrise: int | None       # минуты от местной полуночи
    sunset: int | None
    day_length: int | None    # минуты
    polar: str | None         # "day" | "night" | None
    solar_noon: float | None = None

    @property
    def sunrise_text(self) -> str:
        return fmt_hm(self.sunrise)

    @property
    def sunset_text(self) -> str:
        return fmt_hm(self.sunset)

    @property
    def day_length_text(self) -> str:
        return fmt_duration(self.day_length)

    @property
    def day_length_short(self) -> str:
        if self.day_length is None:
            return "—"
        h, m = divmod(int(round(self.day_length)), 60)
        return f"{h}:{m:02d}"

    def short(self) -> str:
        """Короткая сводка для строки состояния."""
        if self.polar == "day":
            return "полярный день"
        if self.polar == "night":
            return "полярная ночь"
        return f"{self.sunrise_text}–{self.sunset_text} ({self.day_length_short})"

    def summary(self) -> str:
        if self.polar == "day":
            return "Полярный день · солнце не заходит · 24 ч"
        if self.polar == "night":
            return "Полярная ночь · солнце не восходит · 0 ч"
        return (f"Восход {self.sunrise_text} · закат {self.sunset_text} · "
                f"долгота дня {self.day_length_text}")


def _sun_terms(jd: float) -> tuple[float, float, float]:
    """Склонение (рад), уравнение времени (мин), долгота Солнца (град)."""
    t = (jd - 2451545.0) / 36525.0
    l0 = (280.46646 + t * (36000.76983 + t * 0.0003032)) % 360.0
    m = 357.52911 + t * (35999.05029 - 0.0001537 * t)
    e = 0.016708634 - t * (0.000042037 + 0.0000001267 * t)
    mr = m * RAD
    c = ((1.914602 - t * (0.004817 + 0.000014 * t)) * math.sin(mr)
         + (0.019993 - 0.000101 * t) * math.sin(2 * mr)
         + 0.000289 * math.sin(3 * mr))
    true_long = l0 + c
    omega = 125.04 - 1934.136 * t
    lam = true_long - 0.00569 - 0.00478 * math.sin(omega * RAD)
    eps0 = 23.0 + (26.0 + (21.448 - t * (46.815 + t * (0.00059 - t * 0.001813))) / 60.0) / 60.0
    eps = eps0 + 0.00256 * math.cos(omega * RAD)
    lam_r = lam * RAD
    eps_r = eps * RAD
    decl = math.asin(math.sin(eps_r) * math.sin(lam_r))
    y = math.tan(eps_r / 2.0) ** 2
    l0r = l0 * RAD
    eqtime = 4.0 * DEG * (
        y * math.sin(2 * l0r)
        - 2.0 * e * math.sin(mr)
        + 4.0 * e * y * math.sin(mr) * math.cos(2 * l0r)
        - 0.5 * y * y * math.sin(4 * l0r)
        - 1.25 * e * e * math.sin(2 * mr)
    )
    return decl, eqtime, lam % 360.0


def _adjust_event_minutes(m: float, d: date, loc: Location,
                          base_offset: int) -> tuple[float, int]:
    """Уточняет местное время события с учётом перехода на летнее время."""
    # m — минуты от местной полуночи по смещению base_offset
    try:
        guess = datetime.combine(d, time(0)) + timedelta(minutes=m)
        off = loc.offset_minutes(guess)
    except Exception:  # noqa: BLE001
        off = base_offset
    return m + (off - base_offset), off


def sun_info(d: date, loc: Location) -> SunInfo:
    """Восход, закат и долгота дня для даты и места."""
    lat = max(-90.0, min(90.0, float(loc.lat)))
    lon = float(loc.lon)
    noon_local = datetime.combine(d, time(12))
    try:
        offset = loc.offset_minutes(noon_local)
    except Exception:  # noqa: BLE001
        offset = int(loc.utc_offset_min)
    utc_noon = noon_local - timedelta(minutes=offset)
    jd = jd_from_datetime(utc_noon)
    decl, eqtime, _ = _sun_terms(jd)
    # Солнечный полдень по местным часам (минуты от полуночи)
    noon_min = 720.0 - 4.0 * lon - eqtime + offset
    lat_r = lat * RAD
    decl_r = decl
    denom = math.cos(lat_r) * math.cos(decl_r)
    if abs(denom) < 1e-12:
        cos_ha = -2.0 if math.sin(lat_r) * math.sin(decl_r) > 0 else 2.0
    else:
        cos_ha = ((math.sin(SUN_HORIZON * RAD)
                   - math.sin(lat_r) * math.sin(decl_r)) / denom)
    if cos_ha >= 1.0:
        return SunInfo(None, None, 0, "night", noon_min % 1440.0)
    if cos_ha <= -1.0:
        return SunInfo(None, None, 1440, "day", noon_min % 1440.0)
    ha = math.degrees(math.acos(cos_ha))
    sunrise_f = noon_min - 4.0 * ha
    sunset_f = noon_min + 4.0 * ha
    sunrise_wall, off_rise = _adjust_event_minutes(sunrise_f, d, loc, offset)
    sunset_wall, off_set = _adjust_event_minutes(sunset_f, d, loc, offset)
    sunrise = int(round(sunrise_wall))
    sunset = int(round(sunset_wall))
    # Продолжительность дня считаем по тем же округлённым значениям
    # восхода и заката, которые показываются пользователю.
    if off_rise == off_set:
        day_length = max(0, sunset - sunrise)
    else:
        day_length = int(round((sunset_wall - off_set)
                               - (sunrise_wall - off_rise)))
        if day_length <= 0:
            day_length = max(0, sunset - sunrise)
    return SunInfo(sunrise, sunset, day_length, None, noon_min % 1440.0)


# ---------- луна ----------


def _moon_ecliptic(jd: float) -> tuple[float, float, float, float]:
    """Геоцентрические эклиптические координаты Луны (град, град, радиус)
    и долгота Солнца (град)."""
    d = jd - 2451543.5
    # Солнце (для фазы)
    ws = 282.9404 + 4.70935e-5 * d
    es = 0.016709 - 1.151e-9 * d
    ms = (356.0470 + 0.9856002585 * d) % 360.0
    ms_r = ms * RAD
    e_sun = ms + DEG * es * math.sin(ms_r) * (1.0 + es * math.cos(ms_r))
    xv_s = math.cos(e_sun * RAD) - es
    yv_s = math.sqrt(1.0 - es * es) * math.sin(e_sun * RAD)
    v_s = math.atan2(yv_s, xv_s) * DEG
    lons = (v_s + ws) % 360.0
    # Элементы Луны
    n = (125.1228 - 0.0529538083 * d) % 360.0
    inc = 5.1454
    w = (318.0634 + 0.1643573223 * d) % 360.0
    a = 60.2666
    e = 0.054900
    m = (115.3654 + 13.0649929509 * d) % 360.0
    m_r = m * RAD
    e_m = m + DEG * e * math.sin(m_r) * (1.0 + e * math.cos(m_r))
    for _ in range(4):
        e_m = e_m - (e_m - DEG * e * math.sin(e_m * RAD) - m) / (1.0 - e * math.cos(e_m * RAD))
    xv = a * (math.cos(e_m * RAD) - e)
    yv = a * math.sqrt(1.0 - e * e) * math.sin(e_m * RAD)
    v = math.atan2(yv, xv) * DEG
    r = math.sqrt(xv * xv + yv * yv)
    vw = v + w
    vw_r = vw * RAD
    n_r = n * RAD
    inc_r = inc * RAD
    xh = r * (math.cos(n_r) * math.cos(vw_r)
              - math.sin(n_r) * math.sin(vw_r) * math.cos(inc_r))
    yh = r * (math.sin(n_r) * math.cos(vw_r)
              + math.cos(n_r) * math.sin(vw_r) * math.cos(inc_r))
    zh = r * math.sin(vw_r) * math.sin(inc_r)
    lon = math.atan2(yh, xh) * DEG
    lat = math.atan2(zh, math.sqrt(xh * xh + yh * yh)) * DEG
    # Возмущения
    lm = m + w + n
    ls = ms + ws
    d_ang = (lm - ls) * RAD
    f = (lm - n) * RAD
    mr = m_r
    lon += (
        -1.274 * math.sin(mr - 2 * d_ang)
        + 0.658 * math.sin(2 * d_ang)
        - 0.186 * math.sin(ms_r)
        - 0.059 * math.sin(2 * mr - 2 * d_ang)
        - 0.057 * math.sin(mr - 2 * d_ang + ms_r)
        + 0.053 * math.sin(mr + 2 * d_ang)
        + 0.046 * math.sin(2 * d_ang - ms_r)
        + 0.041 * math.sin(mr - ms_r)
        - 0.035 * math.sin(d_ang)
        - 0.031 * math.sin(mr + ms_r)
        - 0.015 * math.sin(2 * f - 2 * d_ang)
        + 0.011 * math.sin(mr - 4 * d_ang)
    )
    lat += (
        -0.173 * math.sin(f - 2 * d_ang)
        - 0.055 * math.sin(mr - f - 2 * d_ang)
        - 0.046 * math.sin(mr + f - 2 * d_ang)
        + 0.033 * math.sin(f + 2 * d_ang)
        + 0.017 * math.sin(2 * mr + f)
    )
    r += -0.58 * math.cos(mr - 2 * d_ang) - 0.46 * math.cos(2 * d_ang)
    return lon % 360.0, lat, r, lons


def _moon_equatorial(jd: float) -> tuple[float, float, float, float, float]:
    """RA (часы), Dec (рад), расстояние, эклипт. долгота, широта."""
    lon, lat, r, sun_lon = _moon_ecliptic(jd)
    d = jd - 2451543.5
    eps = (23.4393 - 3.563e-7 * d) * RAD
    lon_r = lon * RAD
    lat_r = lat * RAD
    x = r * math.cos(lon_r) * math.cos(lat_r)
    y = r * math.sin(lon_r) * math.cos(lat_r)
    z = r * math.sin(lat_r)
    ye = y * math.cos(eps) - z * math.sin(eps)
    ze = y * math.sin(eps) + z * math.cos(eps)
    ra = (math.atan2(ye, x) * DEG) % 360.0
    dec = math.atan2(ze, math.sqrt(x * x + ye * ye))
    return ra / 15.0, dec, r, lon, lat


def _gmst_hours(jd: float) -> float:
    gmst = (280.46061837 + 360.98564736629 * (jd - 2451545.0)
            + 0.000387933 * ((jd - 2451545.0) / 36525.0) ** 2)
    return (gmst % 360.0) / 15.0


def moon_altitude(jd: float, lat_deg: float, lon_deg: float) -> float:
    ra_h, dec, _, _, _ = _moon_equatorial(jd)
    lst = (_gmst_hours(jd) + lon_deg / 15.0) % 24.0
    ha = (lst - ra_h) % 24.0
    if ha > 12.0:
        ha -= 24.0
    ha_r = ha * 15.0 * RAD
    lat_r = lat_deg * RAD
    alt = math.asin(
        math.sin(lat_r) * math.sin(dec)
        + math.cos(lat_r) * math.cos(dec) * math.cos(ha_r)
    )
    return alt * DEG


def _phase_angle(jd: float) -> float:
    """Элонгация Луны от Солнца по долготе, 0..360° (0 — новолуние)."""
    lon, _, _, sun_lon = _moon_ecliptic(jd)
    return (lon - sun_lon) % 360.0


def _phase_index(elong: float) -> int:
    return int(((elong + 22.5) % 360.0) // 45.0) % 8


def _illumination(elong: float) -> float:
    return (1.0 - math.cos(elong * RAD)) / 2.0


def _find_new_moons(jd_start: float, jd_end: float) -> list[float]:
    """Моменты новолуний (JD UTC) в интервале."""
    result: list[float] = []
    step = 0.25
    t = jd_start
    prev = _phase_angle(t)
    while t < jd_end:
        t2 = min(t + step, jd_end)
        cur = _phase_angle(t2)
        # Фаза растёт; новолуние — проход через 360 -> 0
        if cur < prev - 180.0:
            lo, hi = t, t2
            for _ in range(24):
                mid = (lo + hi) / 2.0
                val = _phase_angle(mid)
                signed = val - 360.0 if val > 180.0 else val
                if signed < 0:
                    lo = mid
                else:
                    hi = mid
            result.append((lo + hi) / 2.0)
        prev = cur
        if t2 >= jd_end:
            break
        t = t2
    return result


def _utc_to_local_wall(dt_utc: datetime, loc: Location) -> datetime:
    try:
        tz = loc.tzinfo()
        return dt_utc.replace(tzinfo=timezone.utc).astimezone(tz).replace(tzinfo=None)
    except Exception:  # noqa: BLE001
        return dt_utc + timedelta(minutes=int(loc.utc_offset_min))


def _day_bounds_jd(d: date, loc: Location) -> tuple[float, float]:
    """Начало и конец местных суток d в JD UTC (с учётом DST)."""
    start = datetime.combine(d, time(0))
    jd_start = loc.to_jd(start)
    if d < date.max:
        try:
            end_local = datetime.combine(d + timedelta(days=1), time(0))
            jd_end = loc.to_jd(end_local)
        except OverflowError:
            jd_end = jd_start + 1.0
    else:
        jd_end = jd_start + 1.0
    if jd_end <= jd_start:
        jd_end = jd_start + 1.0
    return jd_start, jd_end


def _moon_events(jd_start: float, jd_end: float, loc: Location,
                 step_min: int = 20) -> dict:
    """Сканирует местные сутки и ищет восход/заход Луны (JD UTC)."""
    lat, lon = float(loc.lat), float(loc.lon)
    total_min = max(1.0, (jd_end - jd_start) * 1440.0)
    step = float(step_min)
    t = 0.0
    prev_alt = moon_altitude(jd_start, lat, lon) - MOON_HORIZON
    min_alt = max_alt = prev_alt
    rises: list[float] = []
    sets: list[float] = []
    while t < total_min - 1e-9:
        t2 = min(total_min, t + step)
        alt = moon_altitude(jd_start + t2 / 1440.0, lat, lon) - MOON_HORIZON
        if alt < min_alt:
            min_alt = alt
        if alt > max_alt:
            max_alt = alt
        if (prev_alt <= 0.0 < alt) or (prev_alt >= 0.0 > alt):
            lo, hi = t, t2
            lo_v = prev_alt
            for _ in range(16):
                mid = (lo + hi) / 2.0
                mv = moon_altitude(jd_start + mid / 1440.0, lat, lon) - MOON_HORIZON
                if (lo_v <= 0.0 and mv <= 0.0) or (lo_v >= 0.0 and mv >= 0.0):
                    lo, lo_v = mid, mv
                else:
                    hi = mid
            moment = jd_start + ((lo + hi) / 2.0) / 1440.0
            if prev_alt <= 0.0 < alt:
                rises.append(moment)
            else:
                sets.append(moment)
        prev_alt = alt
        t = t2
    always_up = not rises and not sets and min_alt >= 0.0
    always_down = not rises and not sets and max_alt <= 0.0 and not always_up
    return {
        "rises": rises, "sets": sets, "jd_start": jd_start,
        "always_up": always_up, "always_down": always_down,
    }


def _event_local_minutes(jd_event: float, d: date, loc: Location,
                         jd_start: float) -> int:
    """Местное время события в минутах от полуночи d."""
    day_start = datetime.combine(d, time(0))
    try:
        utc_dt = _jd_to_datetime_utc(jd_event)
        local_dt = _utc_to_local_wall(utc_dt, loc)
        minutes = (local_dt - day_start).total_seconds() / 60.0
    except Exception:  # noqa: BLE001
        minutes = (jd_event - jd_start) * 1440.0
    if minutes < -1.0 or minutes > 1441.0:
        return -1
    return int(round(minutes)) % 1440


def _local_noon_jd(d: date, loc: Location) -> float:
    try:
        noon = datetime.combine(d, time(12))
        return loc.to_jd(noon)
    except Exception:  # noqa: BLE001
        return _jd_at_utc(d.year, d.month, d.day, 12.0) - loc.utc_offset_min / 1440.0


def _zodiac_index(lon_deg: float) -> int:
    return int((lon_deg % 360.0) // 30.0) % 12


def _zodiac_index_from_jd(jd: float) -> int:
    """Знак зодиака по тропической эклиптической долготе Луны."""
    # Долгота в _moon_ecliptic датирована равноденствием даты; для знаков
    # зодиака используется та же тропическая система.
    lon, _, _, _ = _moon_ecliptic(jd)
    return _zodiac_index(lon)


@dataclass(frozen=True)
class MoonInfo:
    illum: float           # 0..100 %
    phase_index: int       # 0..7
    phase_name: str
    age_days: float
    lunar_day: int
    zodiac_index: int
    zodiac_name: str
    moonrise: int | None   # мин от местной полуночи
    moonset: int | None
    rise_state: str = "normal"  # normal | always_up | always_down
    approx_day: bool = False
    elong: float = 0.0     # элонгация 0..360° для рисования фазы

    @property
    def zodiac_sign(self) -> str:
        return ZODIAC_SIGNS[self.zodiac_index]

    @property
    def illum_text(self) -> str:
        return f"{int(round(self.illum))}%"

    @property
    def moonrise_text(self) -> str:
        return fmt_hm(self.moonrise)

    @property
    def moonset_text(self) -> str:
        return fmt_hm(self.moonset)

    @property
    def day_text(self) -> str:
        text = f"{self.lunar_day}-й лунный день"
        if self.approx_day:
            text += " (примерно)"
        return text

    @property
    def zodiac_text(self) -> str:
        return f"{self.zodiac_name} {self.zodiac_sign}"

    def rise_set_text(self) -> str:
        if self.rise_state == "always_up":
            return "Луна не заходит"
        if self.rise_state == "always_down":
            return "Луна не восходит"
        return f"Восход {self.moonrise_text} · заход {self.moonset_text}"

    def short(self) -> str:
        """Короткая сводка для строки состояния."""
        return f"{self.phase_name}, {self.illum_text}, {self.lunar_day}-й л.д."

    def summary(self) -> str:
        return (f"{self.phase_name}, {self.illum_text} · {self.day_text} · "
                f"знак зодиака: {self.zodiac_text} · {self.rise_set_text()}")


@dataclass
class AstroYear:
    year: int
    location: Location
    sun: dict[date, SunInfo]
    moon: dict[date, MoonInfo]


def _date_range(start: date, end: date):
    cur = start
    while cur <= end:
        yield cur
        if cur == date.max:
            break
        try:
            cur += timedelta(days=1)
        except OverflowError:
            break


def _safe_shift(d: date, days: int) -> date:
    try:
        return d + timedelta(days=days)
    except OverflowError:
        return date.min if days < 0 else date.max


@lru_cache(maxsize=8)
def compute_year(year: int, location: Location) -> AstroYear:
    """Считает солнце и Луну на весь год для выбранного места."""
    y = max(1, min(9999, int(year)))
    year_start = date(y, 1, 1)
    year_end = date(y, 12, 31)
    # Расширенный диапазон для лунных дней (новолуние перед 1 января)
    scan_start = _safe_shift(year_start, -35)
    scan_end = _safe_shift(year_end, 1)
    sun: dict[date, SunInfo] = {}
    for d in _date_range(year_start, year_end):
        sun[d] = sun_info(d, location)

    # Восходы/заходы Луны по местным дням (с учётом длины суток при DST)
    day_events: dict[date, dict] = {}
    rise_jds: list[float] = []
    for d in _date_range(scan_start, scan_end):
        jd0, jd1 = _day_bounds_jd(d, location)
        ev = _moon_events(jd0, jd1, location)
        day_events[d] = ev
        rise_jds.extend(ev["rises"])
    rise_jds.sort()

    # Новолуния в UTC JD на расширенном интервале
    jd_start = _day_bounds_jd(scan_start, location)[0] - 1.0
    jd_end = _day_bounds_jd(scan_end, location)[1] + 1.0
    new_moons = _find_new_moons(jd_start, jd_end)

    moon: dict[date, MoonInfo] = {}
    for d in _date_range(year_start, year_end):
        noon_jd = _local_noon_jd(d, location)
        lon, lat, r, sun_lon = _moon_ecliptic(noon_jd)
        elong = (lon - sun_lon) % 360.0
        phase_idx = _phase_index(elong)
        illum = _illumination(elong) * 100.0
        # Возраст по времени от предыдущего новолуния
        prev_nm = None
        for nm in new_moons:
            if nm <= noon_jd:
                prev_nm = nm
            else:
                break
        if prev_nm is None and new_moons:
            prev_nm = new_moons[0]
            if prev_nm > noon_jd:
                # Новолуние ещё впереди — берём предыдущее (за пределами окна)
                age0 = (elong / 360.0) * SYNODIC_MONTH
                prev_nm = noon_jd - (SYNODIC_MONTH - age0)
        age = (noon_jd - prev_nm) if prev_nm is not None else (
            elong / 360.0 * SYNODIC_MONTH)
        if age < 0:
            age += SYNODIC_MONTH
        # Лунный день по восходам Луны после новолуния
        approx_day = False
        if prev_nm is not None:
            rises_after = [r for r in rise_jds if prev_nm <= r <= noon_jd]
            if rises_after:
                lunar_day = 1 + len(rises_after)
            elif age <= 1.5:
                lunar_day = 1
            else:
                lunar_day = int(age) + 1
                approx_day = True
        else:
            lunar_day = int(age) + 1
            approx_day = True
        lunar_day = max(1, min(30, lunar_day))
        z_idx = _zodiac_index(lon)
        ev = day_events.get(d, {
            "rises": [], "sets": [], "jd_start": _day_bounds_jd(d, location)[0],
            "always_up": False, "always_down": False,
        })
        rise_min = None
        set_min = None
        if ev["rises"]:
            vals = [_event_local_minutes(j, d, location, ev["jd_start"])
                    for j in ev["rises"]]
            vals = [v for v in vals if v >= 0]
            if vals:
                rise_min = min(vals)
        if ev["sets"]:
            vals = [_event_local_minutes(j, d, location, ev["jd_start"])
                    for j in ev["sets"]]
            vals = [v for v in vals if v >= 0]
            if vals:
                set_min = min(vals)
        if ev["always_up"]:
            state = "always_up"
        elif ev["always_down"]:
            state = "always_down"
        else:
            state = "normal"
        moon[d] = MoonInfo(
            illum=illum,
            phase_index=phase_idx,
            phase_name=PHASE_NAMES[phase_idx],
            age_days=age,
            lunar_day=lunar_day,
            zodiac_index=z_idx,
            zodiac_name=ZODIAC_NAMES[z_idx],
            moonrise=rise_min,
            moonset=set_min,
            rise_state=state,
            approx_day=approx_day,
            elong=elong,
        )
    return AstroYear(y, location, sun, moon)


# ---------- форматирование ----------


def fmt_hm(minutes: int | float | None) -> str:
    if minutes is None:
        return "—"
    total = int(round(minutes)) % 1440
    h, m = divmod(total, 60)
    return f"{h:02d}:{m:02d}"


def fmt_duration(minutes: int | None) -> str:
    if minutes is None:
        return "—"
    total = int(round(minutes))
    h, m = divmod(total, 60)
    return f"{h} ч {m:02d} мин"


def selftest() -> tuple[bool, str]:
    """Небольшая самопроверка расчётов (используется в --selftest)."""
    try:
        moscow = Location("Москва", 55.752, 37.6178, "Europe/Moscow", 180)
        # Летнее солнцестояние: долгий день, зимнее — короткий
        summer = sun_info(date(2026, 6, 21), moscow)
        winter = sun_info(date(2026, 12, 21), moscow)
        assert summer.day_length and 1000 < summer.day_length < 1100, summer
        assert winter.day_length and 400 < winter.day_length < 500, winter
        assert summer.sunrise is not None and summer.sunset is not None
        assert summer.day_length == summer.sunset - summer.sunrise, summer
        assert winter.sunrise is not None and winter.sunset is not None
        assert winter.day_length == winter.sunset - winter.sunrise, winter
        # Закат после местной полуночи (Рейкьявик в июне) не обрезается
        reykjavik = Location(
            "Рейкьявик", 64.1355, -21.8954, "Atlantic/Reykjavik", 0)
        rk = sun_info(date(2026, 6, 21), reykjavik)
        assert rk.sunrise is not None and rk.sunset is not None
        assert rk.sunset > 1440 and rk.day_length == rk.sunset - rk.sunrise, rk
        # Мурманск: полярный день летом и полярная ночь зимой
        murmansk = Location("Мурманск", 68.9585, 33.0827, "Europe/Moscow", 180)
        assert sun_info(date(2026, 6, 21), murmansk).polar == "day"
        assert sun_info(date(2026, 12, 21), murmansk).polar == "night"
        # Летнее время: Берлин в июле UTC+2, в январе UTC+1
        berlin = Location("Берлин", 52.5244, 13.4105, "Europe/Berlin", 60)
        bs = sun_info(date(2026, 7, 1), berlin)
        bw = sun_info(date(2026, 1, 15), berlin)
        assert bs.sunrise is not None and 270 <= bs.sunrise <= 310, bs
        assert bw.sunrise is not None and 470 <= bw.sunrise <= 510, bw
        # Фаза Луны: около полнолуния освещённость близка к 100 %,
        # около новолуния — к 0 %
        ay = compute_year(2026, moscow)
        full = max(ay.moon.items(), key=lambda kv: kv[1].illum)
        new = min(ay.moon.items(), key=lambda kv: kv[1].illum)
        assert full[1].illum > 99.0, full
        assert new[1].illum < 1.5, new
        assert len(ay.sun) == 365 and len(ay.moon) == 365
        with_rs = sum(1 for m in ay.moon.values() if m.moonrise is not None)
        assert with_rs > 300, with_rs
        assert all(1 <= m.lunar_day <= 30 for m in ay.moon.values())
        return True, "astro=ok"
    except Exception as exc:  # noqa: BLE001
        return False, f"astro=fail: {exc!r}"
