"""Справочник городов мира (население более 50 000) для солнца и Луны.

Данные: GeoNames (cities5000, лицензия CC BY 4.0, https://www.geonames.org/),
отфильтрованы по населению > 50 000 (без кварталов и микрорайонов) и
сгруппированы по странам. Русские названия — из alternateNames GeoNames.
Файл cities_data.json.gz лежит рядом с программой и включается в exe.
"""

from __future__ import annotations

import gzip
import json
import sys
from dataclasses import dataclass
from datetime import datetime, timezone
from functools import lru_cache
from pathlib import Path

try:
    from zoneinfo import ZoneInfo
except Exception:  # pragma: no cover
    ZoneInfo = None  # type: ignore

from astro import Location

DATA_FILE = "cities_data.json.gz"
CUSTOM_LOCATION_TITLE = "Другое место"


@dataclass(frozen=True)
class City:
    country_code: str
    country_name: str
    name: str
    region: str
    population: int
    lat: float
    lon: float
    tz: str
    name_en: str = ""

    def label(self) -> str:
        parts = [self.name]
        if self.region and self.region.casefold() != self.name.casefold():
            parts.append(self.region)
        return ", ".join(parts)

    def full_label(self) -> str:
        base = f"{self.label()}, {self.country_name}"
        if self.population:
            base += f" · {self.population:,}".replace(",", " ")
        return base

    def region_label(self) -> str:
        if self.region and self.region.casefold() != self.name.casefold():
            return self.region
        return ""

    def location(self) -> Location:
        return Location(
            title=f"{self.name}, {self.country_name}",
            lat=self.lat,
            lon=self.lon,
            tz_name=self.tz,
            utc_offset_min=_current_offset_min(self.tz),
            country=self.country_code,
            city=self.name,
            region=self.region,
            custom=False,
        )


@dataclass(frozen=True)
class Country:
    code: str
    name: str
    cities: tuple[City, ...]


def _current_offset_min(tz_name: str) -> int:
    """Текущее смещение часового пояса (запасной вариант, если нет tzdata)."""
    if not tz_name or ZoneInfo is None:
        return 0
    try:
        off = datetime.now(timezone.utc).astimezone(ZoneInfo(tz_name)).utcoffset()
        return int(round(off.total_seconds() / 60)) if off is not None else 0
    except Exception:  # noqa: BLE001
        return 0


def _data_path() -> Path:
    base = getattr(sys, "_MEIPASS", None)
    if getattr(sys, "frozen", False) and base:
        return Path(base) / DATA_FILE
    return Path(__file__).resolve().with_name(DATA_FILE)


@lru_cache(maxsize=1)
def load_countries() -> tuple[Country, ...]:
    path = _data_path()
    try:
        with gzip.open(path, "rt", encoding="utf-8") as f:
            raw = json.load(f)
    except Exception:  # noqa: BLE001
        return (Country(
            "RU", "Россия",
            (City("RU", "Россия", "Москва", "Москва", 10381222,
                  55.752, 37.6178, "Europe/Moscow", "Moscow"),),
        ),)
    result: list[Country] = []
    for item in raw.get("countries", []):
        code = str(item.get("code") or "")
        name = str(item.get("name") or code)
        cities: list[City] = []
        for c in item.get("cities", []):
            try:
                cities.append(City(
                    country_code=code,
                    country_name=name,
                    name=str(c[0]),
                    region=str(c[1] or ""),
                    population=int(c[2] or 0),
                    lat=float(c[3]),
                    lon=float(c[4]),
                    tz=str(c[5] or ""),
                    name_en=str(c[6] or "") if len(c) > 6 else "",
                ))
            except (IndexError, ValueError, TypeError):
                continue
        result.append(Country(code, name, tuple(cities)))
    # Россия всегда первой, остальные — по алфавиту
    result.sort(key=lambda c: (0 if c.code == "RU" else 1, c.name.casefold()))
    return tuple(result)


def countries() -> tuple[Country, ...]:
    return load_countries()


def get_country(code: str) -> Country | None:
    code = (code or "").upper()
    for country in load_countries():
        if country.code == code:
            return country
    return None


def default_city() -> City:
    ru = get_country("RU")
    if ru is not None:
        for city in ru.cities:
            if city.name == "Москва":
                return city
        if ru.cities:
            return ru.cities[0]
    all_countries = load_countries()
    if all_countries and all_countries[0].cities:
        return all_countries[0].cities[0]
    return City("RU", "Россия", "Москва", "Москва", 10381222,
                55.752, 37.6178, "Europe/Moscow", "Moscow")


def default_location() -> Location:
    return default_city().location()


def largest_city(country_code: str) -> City | None:
    country = get_country(country_code)
    if country is None or not country.cities:
        return None
    return max(country.cities, key=lambda c: c.population)


def find_city(country_code: str, name: str,
              lat: float | None = None, lon: float | None = None) -> City | None:
    country = get_country(country_code)
    if country is None:
        return None
    matches = [c for c in country.cities if c.name == name]
    if not matches:
        low = _norm(name)
        matches = [c for c in country.cities if _norm(c.name) == low]
    if not matches:
        return None
    if lat is not None and lon is not None:
        matches.sort(key=lambda c: abs(c.lat - lat) + abs(c.lon - lon))
    else:
        matches.sort(key=lambda c: -c.population)
    return matches[0]


def _norm(text: str) -> str:
    return " ".join(
        (text or "").casefold().replace("ё", "е").replace("-", " ").split()
    )


def filter_cities(country_code: str, query: str = "") -> list[City]:
    """Города страны, в названии/регионе/английском имени которых есть query."""
    country = get_country(country_code)
    if country is None:
        return []
    q = _norm(query)
    if not q:
        return list(country.cities)
    result = []
    for city in country.cities:
        hay = _norm(" ".join((city.name, city.region, city.name_en)))
        if q in hay:
            result.append(city)
    return result


def resolve_city(country_code: str, text: str) -> City | None:
    """Находит город по точному названию или по строке поиска."""
    text = (text or "").strip()
    if not text:
        return None
    country = get_country(country_code)
    if country is not None:
        for city in country.cities:
            if text == city.name or text == city.full_label():
                return city
        low = _norm(text)
        for city in country.cities:
            if _norm(city.name) == low:
                return city
    found = filter_cities(country_code, text)
    if len(found) == 1:
        return found[0]
    return None


def format_utc_offset(minutes: int) -> str:
    sign = "+" if minutes >= 0 else "−"
    m = abs(int(minutes))
    h, mm = divmod(m, 60)
    return f"UTC{sign}{h:02d}:{mm:02d}" if mm else f"UTC{sign}{h}"


def location_summary(location: Location) -> str:
    coords = f"{location.lat:.4f}, {location.lon:.4f}"
    try:
        off = location.offset_minutes(datetime.now())
    except Exception:  # noqa: BLE001
        off = location.utc_offset_min
    title = location.title or location.city or CUSTOM_LOCATION_TITLE
    return f"{title} · {coords} · {format_utc_offset(off)}"


def save_location(db, location: Location) -> None:
    """Сохраняет выбранное место в таблицу settings."""
    try:
        if location.custom:
            db.set_setting("geo_custom", "1")
            db.set_setting("geo_lat", f"{location.lat:.4f}")
            db.set_setting("geo_lon", f"{location.lon:.4f}")
            db.set_setting(
                "geo_utc_offset_min", str(int(location.utc_offset_min)))
            return
        db.set_setting("geo_custom", "0")
        db.set_setting("geo_country", location.country or "RU")
        db.set_setting("geo_city", location.city or location.title)
        db.set_setting("geo_region", location.region or "")
        db.set_setting("geo_lat", f"{location.lat:.4f}")
        db.set_setting("geo_lon", f"{location.lon:.4f}")
        db.set_setting("geo_tz", location.tz_name or "")
        try:
            off = location.offset_minutes(datetime.now())
        except Exception:  # noqa: BLE001
            off = location.utc_offset_min
        db.set_setting("geo_utc_offset_min", str(int(off)))
    except Exception:  # noqa: BLE001
        pass


def load_location(db) -> Location:
    """Загружает сохранённое место или Москву по умолчанию."""
    get = db.get_setting
    try:
        if (get("geo_custom", "0") or "0") == "1":
            lat = max(-90.0, min(90.0, float(get("geo_lat", "55.752"))))
            lon = max(-180.0, min(180.0, float(get("geo_lon", "37.6178"))))
            off = max(-720, min(840, int(float(get("geo_utc_offset_min", "180")))))
            return Location(
                CUSTOM_LOCATION_TITLE, lat, lon, "", off, custom=True)
    except (TypeError, ValueError):
        pass
    try:
        code = (get("geo_country", "RU") or "RU").upper()
        name = get("geo_city", "Москва") or "Москва"
        lat = float(get("geo_lat", "55.752") or 55.752)
        lon = float(get("geo_lon", "37.6178") or 37.6178)
        off = int(float(get("geo_utc_offset_min", "180") or 180))
        tz = get("geo_tz", "") or ""
        region = get("geo_region", "") or ""
        city = find_city(code, name, lat, lon)
        if city is not None:
            return city.location()
        country = get_country(code)
        cname = country.name if country is not None else code
        title = f"{name}, {cname}" if cname else name
        return Location(title, lat, lon, tz, off, code, name, region)
    except Exception:  # noqa: BLE001
        return default_location()
