"""Windvorhersage von Open-Meteo (Modelle des DWD: 48 h ICON-D2, danach ICON-EU), mit Zwischenspeicher"""

import json
import logging
import math
import threading
import time
import urllib.request
from urllib.parse import urlencode

log = logging.getLogger(__name__)

URL = "https://api.open-meteo.com/v1/forecast"
FIELDS = ("wind_direction_10m", "wind_speed_10m", "wind_gusts_10m")
MAX_BYTES = 1_000_000
FRESH = 15 * 60
# so lange ist eine ältere Vorhersage besser als keine
STALE = 6 * 3600
# nach einem Fehler nicht jede Anfrage durchreichen
RETRY = 60


class WindError(Exception):
    pass


_lock = threading.Lock()
_cache: dict[tuple[float, float], dict] = {}
_failed: dict[tuple[float, float], float] = {}


def centre(boundary: list | None, positions: list[tuple[float, float]]) -> tuple[float, float] | None:
    """Mitte der Reviergrenze, sonst der Einrichtungen (lat, lon)"""
    points = [(lat, lon) for polygon in boundary or [] for lon, lat in polygon[0]] or positions
    if not points:
        return None
    lats, lons = zip(*points)
    return (min(lats) + max(lats)) / 2, (min(lons) + max(lons)) / 2


def forecast(lat: float, lon: float) -> dict:
    # rund 1 km: das Raster ist gröber, und der Anbieter muss es nicht genauer wissen
    key = (round(lat, 2), round(lon, 2))
    if found := _current(key):
        return found
    # nur ein Abruf gleichzeitig
    with _lock:
        if found := _current(key):
            return found
        try:
            result = parse(_fetch(*key))
        except Exception:
            log.warning("Wind: Abruf fehlgeschlagen", exc_info=True)
            _failed[key] = time.monotonic()
            if found := _current(key):
                return found
            raise WindError("Die Windvorhersage ist gerade nicht erreichbar") from None
        _failed.pop(key, None)
        if len(_cache) >= 50:
            _cache.clear()
        _cache[key] = {**result, "fetched_at": int(time.time())}
        return _cache[key]


def _current(key: tuple[float, float]) -> dict | None:
    """Gültiger Eintrag; kurz nach einem Fehler auch ein älterer"""
    found = _cache.get(key)
    age = time.time() - found["fetched_at"] if found else math.inf
    if age < FRESH:
        return found
    if time.monotonic() - _failed.get(key, -math.inf) < RETRY:
        if age < STALE:
            return found
        raise WindError("Die Windvorhersage ist gerade nicht erreichbar")
    return None


def _fetch(lat: float, lon: float) -> dict:
    query = urlencode({
        "latitude": lat, "longitude": lon, "models": "icon_seamless", "minutely_15": ",".join(FIELDS),
        "daily": "sunrise,sunset", "forecast_days": 4, "timeformat": "unixtime", "timezone": "Europe/Berlin",
    }, safe=",")
    request = urllib.request.Request(f"{URL}?{query}", headers={"User-Agent": "wind-forecast/1.0"})
    with urllib.request.urlopen(request, timeout=8) as src:
        body = src.read(MAX_BYTES + 1)
    if len(body) > MAX_BYTES:
        raise ValueError("Antwort zu groß")
    return json.loads(body)


def parse(data: dict) -> dict:
    """Halbstündliche Schritte; Lücken am Ende der Vorhersage fallen weg"""
    quarter = data["minutely_15"]
    steps = [
        {"at": int(at), "direction": round(direction) % 360, "speed": round(speed), "gusts": round(gusts or speed)}
        for at, direction, speed, gusts in zip(quarter["time"], *(quarter[f] for f in FIELDS), strict=True)
        if at % 1800 == 0 and direction is not None and speed is not None
    ]
    if not steps:
        raise ValueError("Antwort ohne Werte")
    daily = data["daily"]
    sun = [{"rise": int(a), "set": int(b)} for a, b in zip(daily["sunrise"], daily["sunset"], strict=True) if a and b]
    return {"steps": steps, "sun": sun}
