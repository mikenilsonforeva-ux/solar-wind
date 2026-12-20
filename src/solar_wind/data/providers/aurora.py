"""NOAA SWPC OVATION aurora forecast grid (30–90 minute model product)."""
from __future__ import annotations

import math
from datetime import UTC, datetime
from typing import Any

import httpx

from solar_wind.data.providers.network import normalize_proxy_environment

URL = "https://services.swpc.noaa.gov/json/ovation_aurora_latest.json"
MAX_BYTES = 8 * 1024 * 1024


def _time(value: Any) -> str | None:
    if not isinstance(value, str) or not value.strip():
        return None
    stamp = value.strip().replace(" T", "T")
    try:
        parsed = datetime.fromisoformat(stamp.replace("Z", "+00:00"))
        if parsed.tzinfo is None:
            parsed = parsed.replace(tzinfo=UTC)
    except ValueError:
        return None
    return parsed.astimezone(UTC).isoformat()


def nearest_node(
    points: list[dict[str, float]], latitude: float, longitude: float
) -> dict[str, Any] | None:
    """Ближайший к месту узел сетки OVATION (долгота сетки 0…360, место −180…180)."""
    if not points:
        return None
    lat0, lon0 = math.radians(latitude), math.radians(longitude % 360)
    best: tuple[float, dict[str, float]] | None = None
    for point in points:
        lat1, lon1 = math.radians(point["latitude"]), math.radians(point["longitude"])
        a = (
            math.sin((lat1 - lat0) / 2) ** 2
            + math.cos(lat0) * math.cos(lat1) * math.sin((lon1 - lon0) / 2) ** 2
        )
        distance = 2 * 6371.0 * math.asin(math.sqrt(min(1.0, a)))
        if best is None or distance < best[0]:
            best = (distance, point)
    assert best is not None
    distance, point = best
    longitude_out = point["longitude"] - 360 if point["longitude"] > 180 else point["longitude"]
    return {
        "latitude": point["latitude"],
        "longitude": longitude_out,
        "probability": point["probability"],
        "distance_km": round(distance),
    }


def parse_ovation(payload: Any, location: dict[str, Any] | None = None) -> dict[str, Any]:
    """Validate NOAA grid rows [longitude, latitude, aurora probability/intensity]."""
    if not isinstance(payload, dict):
        raise ValueError("OVATION response must be an object")
    observed = _time(payload.get("Observation Time"))
    forecast = _time(payload.get("Forecast Time"))
    if not observed or not forecast:
        raise ValueError("OVATION timestamps are missing or invalid")
    raw = payload.get("coordinates")
    if not isinstance(raw, list):
        raise ValueError("OVATION coordinates are missing")
    points = []
    seen = set()
    for row in raw:
        if not isinstance(row, (list, tuple)) or len(row) < 3:
            continue
        try:
            lon, lat, probability = (float(row[0]), float(row[1]), float(row[2]))
        except (TypeError, ValueError):
            continue
        if not all(math.isfinite(v) for v in (lon, lat, probability)):
            continue
        if not (0 <= lon <= 360 and -90 <= lat <= 90 and 0 <= probability <= 100):
            continue
        key = (lon, lat)
        if key in seen:
            continue
        seen.add(key)
        points.append({"longitude": lon, "latitude": lat, "probability": probability})
    if len(points) < 100:
        raise ValueError(f"OVATION grid is incomplete: only {len(points)} valid points")
    northern = [p for p in points if p["latitude"] >= 0]
    strongest = sorted(
        (p for p in northern if p["probability"] > 0),
        key=lambda p: p["probability"], reverse=True
    )[:30]
    local_node = None
    if isinstance(location, dict):
        try:
            local_node = nearest_node(
                points, float(location["latitude"]), float(location["longitude"])
            )
        except (KeyError, TypeError, ValueError):
            local_node = None
    return {
        "local_node": local_node,
        "observation_time": observed,
        "forecast_time": forecast,
        "data_format": str(payload.get("Data Format") or ""),
        "point_count": len(points),
        "northern_point_count": len(northern),
        "northern_active_count": sum(p["probability"] > 0 for p in northern),
        "northern_max_probability": max((p["probability"] for p in northern), default=None),
        "northern_points": strongest,
        "source": URL,
        "retrieved_at": datetime.now(UTC).isoformat(),
    }


def fetch_ovation(
    timeout: float = 12.0, location: dict[str, Any] | None = None
) -> dict[str, Any]:
    normalize_proxy_environment()
    with httpx.Client(
        timeout=httpx.Timeout(timeout, connect=min(timeout, 6.0)),
        headers={"User-Agent": "SolarWind/0.4"},
        follow_redirects=True,
    ) as client:
        response = client.get(URL)
        response.raise_for_status()
        if len(response.content) > MAX_BYTES:
            raise ValueError("OVATION response exceeds size limit")
        return parse_ovation(response.json(), location)
