"""NASA DONKI: корональные выбросы массы (CME).

Ключ берётся из переменной окружения NASA_API_KEY, иначе используется DEMO_KEY
с жёсткими лимитами запросов. Время прибытия ударной волны (Enlil) — прогноз.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
import math
import os
from typing import Any

import httpx

URL = "https://api.nasa.gov/DONKI/CME"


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


def fetch_cme(days: int = 7, timeout: float = 15.0, *, now: datetime | None = None) -> list:
    now = now or datetime.now(timezone.utc)
    params = {
        "startDate": (now - timedelta(days=days)).strftime("%Y-%m-%d"),
        "endDate": now.strftime("%Y-%m-%d"),
        "api_key": os.environ.get("NASA_API_KEY", "DEMO_KEY"),
    }
    with httpx.Client(timeout=timeout, headers={"User-Agent": "SolarWind/0.4"}) as client:
        response = client.get(URL, params=params)
        response.raise_for_status()
        return parse_cme(response.json())
