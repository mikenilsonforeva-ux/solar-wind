"""NASA DONKI: корональные выбросы массы (CME).

Используется официальный CCMC DONKI API (без ключа api.nasa.gov).
Время прибытия ударной волны (Enlil) — прогноз.
"""

from __future__ import annotations

from collections.abc import Callable
from datetime import datetime, timedelta, timezone
import math
import time
from typing import Any

import httpx

URL = "https://ccmc.gsfc.nasa.gov/DONKI-API/get/CME"
FLR_URL = "https://ccmc.gsfc.nasa.gov/DONKI-API/get/FLR"

# Оперативная сводка обновляется не каждую секунду; кэш снижает нагрузку на CCMC.
CACHE_TTL_SECONDS = 900.0
_clock: Callable[[], float] = time.monotonic
_cache: dict[str, tuple[float, Any]] = {}
_cache_errors: dict[str, str] = {}


def _cached(key: str, ttl: float, loader: Callable[[], Any]) -> Any:
    entry = _cache.get(key)
    if entry is not None and _clock() - entry[0] < ttl:
        return entry[1]
    try:
        value = loader()
    except Exception as exc:
        if entry is None:
            raise
        # Сбой обновления не должен скрывать последний успешно полученный каталог.
        _cache_errors[key] = f"{type(exc).__name__}: {exc}"
        return entry[1]
    _cache[key] = (_clock(), value)
    _cache_errors.pop(key, None)
    return value


def cache_status(key: str) -> dict[str, Any]:
    """Возвращает возраст последнего успешного ответа и ошибку его обновления."""
    entry = _cache.get(key)
    return {
        "stale": key in _cache_errors,
        "age_seconds": max(0.0, _clock() - entry[0]) if entry is not None else None,
        "error": _cache_errors.get(key),
    }


def _number(value: Any) -> float | None:
    try:
        result = float(value)
    except (TypeError, ValueError):
        return None
    return result if math.isfinite(result) else None


def _best_analysis(row: dict[str, Any]) -> dict[str, Any]:
    analyses = [a for a in row.get("cmeAnalyses") or [] if isinstance(a, dict)]
    if not analyses:
        return {}
    accurate = [a for a in analyses if a.get("isMostAccurate")]
    return (accurate or analyses)[-1]


def parse_cme(payload: Any) -> list[dict[str, Any]]:
    """Нормализует список CME: параметры лучшего анализа и прогноз прибытия."""
    if not isinstance(payload, list):
        return []
    events = []
    for row in payload:
        if not isinstance(row, dict) or not isinstance(row.get("startTime"), str):
            continue
        analysis = _best_analysis(row)
        arrivals = [
            enlil.get("estimatedShockArrivalTime")
            for enlil in analysis.get("enlilList") or []
            if isinstance(enlil, dict) and isinstance(enlil.get("estimatedShockArrivalTime"), str)
        ]
        earth = any(
            enlil.get("isEarthGB") is True
            for enlil in analysis.get("enlilList") or [] if isinstance(enlil, dict)
        )
        region = row.get("activeRegionNum")
        events.append({
            "id": str(row.get("activityID") or "—"),
            "start_time": row["startTime"],
            "source_location": str(row.get("sourceLocation") or "—"),
            "region": int(region) if isinstance(region, (int, float)) else None,
            "speed": _number(analysis.get("speed")),
            "type": str(analysis.get("type") or "—"),
            "half_angle": _number(analysis.get("halfAngle")),
            "forecast_arrival": min(arrivals) if arrivals else None,
            "earth_directed_model": earth,
            "linked_events": [
                str(link.get("activityID")) for link in row.get("linkedEvents") or []
                if isinstance(link, dict) and link.get("activityID")
            ],
        })
    return sorted(events, key=lambda event: event["start_time"], reverse=True)


def _get_json(url: str, days: int, timeout: float, now: datetime | None) -> Any:
    now = now or datetime.now(timezone.utc)
    params = {
        "startDate": (now - timedelta(days=days)).strftime("%Y-%m-%d"),
        "endDate": now.strftime("%Y-%m-%d"),
    }
    with httpx.Client(timeout=timeout, headers={"User-Agent": "SolarWind/0.5"}) as client:
        response = client.get(url, params=params)
        response.raise_for_status()
        return response.json()


def fetch_cme(days: int = 7, timeout: float = 15.0, *, now: datetime | None = None,
              ttl: float = CACHE_TTL_SECONDS) -> list:
    return _cached(f"cme:{days}", ttl,
                   lambda: parse_cme(_get_json(URL, days, timeout, now)))


def noaa_region_number(number: Any) -> int | None:
    """DONKI использует пятизначные номера (13590), NOAA SRS — четырёхзначные (3590)."""
    if not isinstance(number, (int, float)) or number <= 0:
        return None
    number = int(number)
    return number - 10_000 if number >= 10_000 else number


def parse_flr(payload: Any) -> list[dict[str, Any]]:
    """Нормализует каталог вспышек DONKI: пик, класс, область, источник и связанные события."""
    if not isinstance(payload, list):
        return []
    events = []
    for row in payload:
        if not isinstance(row, dict) or not isinstance(row.get("peakTime"), str):
            continue
        events.append({
            "id": str(row.get("flrID") or "—"),
            "begin_time": row.get("beginTime"),
            "peak_time": row["peakTime"],
            "end_time": row.get("endTime"),
            "class_type": str(row.get("classType") or "—"),
            "source_location": str(row.get("sourceLocation") or "—"),
            "region": noaa_region_number(row.get("activeRegionNum")),
            "linked_events": [
                str(link.get("activityID")) for link in row.get("linkedEvents") or []
                if isinstance(link, dict) and link.get("activityID")
            ],
        })
    return sorted(events, key=lambda event: event["peak_time"], reverse=True)


def fetch_flr(days: int = 7, timeout: float = 15.0, *, now: datetime | None = None,
              ttl: float = CACHE_TTL_SECONDS) -> list:
    return _cached(f"flr:{days}", ttl,
                   lambda: parse_flr(_get_json(FLR_URL, days, timeout, now)))
