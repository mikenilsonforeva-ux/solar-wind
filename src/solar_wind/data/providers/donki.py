"""NASA DONKI: корональные выбросы массы (CME).

Ключ берётся из переменной окружения NASA_API_KEY, иначе используется DEMO_KEY
с жёсткими лимитами запросов. Время прибытия ударной волны (Enlil) — прогноз.
"""

from __future__ import annotations

from collections.abc import Callable
from datetime import datetime, timedelta, timezone
import math
import os
import time
from typing import Any

import httpx

URL = "https://api.nasa.gov/DONKI/CME"
FLR_URL = "https://api.nasa.gov/DONKI/FLR"

# DEMO_KEY допускает ~30 запросов в час с одного IP, а оперативная сводка обновляется
# раз в минуту, поэтому ответы DONKI кэшируются.
CACHE_TTL_SECONDS = 900.0
_clock: Callable[[], float] = time.monotonic
_cache: dict[str, tuple[float, Any]] = {}


def _cached(key: str, ttl: float, loader: Callable[[], Any]) -> Any:
    entry = _cache.get(key)
    if entry is not None and _clock() - entry[0] < ttl:
        return entry[1]
    value = loader()  # при сбое исключение уходит наверх, кэш не обновляется
    _cache[key] = (_clock(), value)
    return value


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
        "api_key": os.environ.get("NASA_API_KEY", "DEMO_KEY"),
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
