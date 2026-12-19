"""Local observing conditions for the NOAA OVATION forecast.

Cloud cover comes from Open-Meteo. Solar elevation is calculated locally from
the UTC timestamp and WGS84 coordinates; neither value is folded into OVATION's
model probability.
"""
from __future__ import annotations

from datetime import datetime, timezone
import math
from typing import Any

import httpx

from solar_wind.data.providers.network import normalize_proxy_environment

URL = "https://api.open-meteo.com/v1/forecast"
DEFAULT_LOCATION = {"name": "Gravelines, France", "latitude": 50.986, "longitude": 2.128}
MAX_BYTES = 512 * 1024


def solar_elevation(at: datetime, latitude: float, longitude: float) -> float:
    """Approximate geometric solar elevation (degrees), using NOAA's compact algorithm."""
    if at.tzinfo is None:
        raise ValueError("timestamp must be timezone-aware")
    if not (-90 <= latitude <= 90 and -180 <= longitude <= 180):
        raise ValueError("coordinates are outside WGS84 bounds")
    moment = at.astimezone(timezone.utc)
    day = moment.timetuple().tm_yday
    hour = (moment.hour + moment.minute / 60 + moment.second / 3600)
    gamma = 2 * math.pi / 365 * (day - 1 + (hour - 12) / 24)
    equation = 229.18 * (
        0.000075 + 0.001868 * math.cos(gamma) - 0.032077 * math.sin(gamma)
        - 0.014615 * math.cos(2 * gamma) - 0.040849 * math.sin(2 * gamma)
    )
    declination = (
        0.006918 - 0.399912 * math.cos(gamma) + 0.070257 * math.sin(gamma)
        - 0.006758 * math.cos(2 * gamma) + 0.000907 * math.sin(2 * gamma)
        - 0.002697 * math.cos(3 * gamma) + 0.00148 * math.sin(3 * gamma)
    )
    true_solar_minutes = (hour * 60 + equation + 4 * longitude) % 1440
    hour_angle = math.radians(true_solar_minutes / 4 - 180)
    lat = math.radians(latitude)
    cosine_zenith = (
        math.sin(lat) * math.sin(declination)
        + math.cos(lat) * math.cos(declination) * math.cos(hour_angle)
    )
    return 90 - math.degrees(math.acos(max(-1.0, min(1.0, cosine_zenith))))


def darkness_label(elevation: float) -> str:
    if elevation <= -18:
        return "Астрономическая ночь"
    if elevation <= -12:
        return "Астрономические сумерки"
    if elevation <= -6:
        return "Навигационные сумерки"
    if elevation <= 0:
        return "Гражданские сумерки"
    return "Солнце над горизонтом"


def parse_cloud_forecast(payload: Any, target: datetime) -> dict[str, Any]:
    if not isinstance(payload, dict):
        raise ValueError("Open-Meteo response must be an object")
    hourly = payload.get("hourly")
    if not isinstance(hourly, dict):
        raise ValueError("Open-Meteo hourly forecast is missing")
    times, clouds = hourly.get("time"), hourly.get("cloud_cover")
    if not isinstance(times, list) or not isinstance(clouds, list) or len(times) != len(clouds):
        raise ValueError("Open-Meteo hourly arrays are invalid")
    if not times:
        raise ValueError("Open-Meteo hourly forecast is empty")
    if target.tzinfo is None:
        raise ValueError("target timestamp must be timezone-aware")
    target_ts = target.timestamp()
    candidates = []
    for stamp, value in zip(times, clouds):
        try:
            epoch = float(stamp)
            cloud = float(value)
        except (TypeError, ValueError):
            continue
        if not math.isfinite(epoch) or not math.isfinite(cloud) or not 0 <= cloud <= 100:
            continue
        candidates.append((abs(epoch - target_ts), epoch, cloud))
    if not candidates:
        raise ValueError("Open-Meteo contains no valid cloud-cover values")
    _, epoch, cloud = min(candidates, key=lambda item: item[0])
    valid_time = datetime.fromtimestamp(epoch, timezone.utc)
    return {
        "cloud_cover_percent": cloud,
        "forecast_time": valid_time.isoformat(),
        "target_time": target.astimezone(timezone.utc).isoformat(),
        "time_offset_minutes": round(abs(epoch - target_ts) / 60),
        "timezone": str(payload.get("timezone") or "unknown"),
        "grid_latitude": payload.get("latitude"),
        "grid_longitude": payload.get("longitude"),
        "source": URL,
    }


def fetch_local_conditions(
    latitude: float = DEFAULT_LOCATION["latitude"],
    longitude: float = DEFAULT_LOCATION["longitude"],
    forecast_time: str | datetime | None = None,
    timeout: float = 12.0,
    location_name: str | None = None,
) -> dict[str, Any]:
    """Fetch hourly cloud cover and calculate solar elevation for the target time."""
    if not (-90 <= latitude <= 90 and -180 <= longitude <= 180):
        raise ValueError("coordinates are outside WGS84 bounds")
    if isinstance(forecast_time, str):
        target = datetime.fromisoformat(forecast_time.replace("Z", "+00:00"))
    elif isinstance(forecast_time, datetime):
        target = forecast_time
    else:
        target = datetime.now(timezone.utc)
    if target.tzinfo is None:
        target = target.replace(tzinfo=timezone.utc)
    target = target.astimezone(timezone.utc)
    normalize_proxy_environment()
    params = {
        "latitude": latitude,
        "longitude": longitude,
        "hourly": "cloud_cover",
        "forecast_days": 2,
        "timezone": "auto",
        "timeformat": "unixtime",
    }
    with httpx.Client(
        timeout=httpx.Timeout(timeout, connect=min(timeout, 6.0)),
        headers={"User-Agent": "SolarWind/0.4"},
        follow_redirects=True,
    ) as client:
        response = client.get(URL, params=params)
        response.raise_for_status()
        if len(response.content) > MAX_BYTES:
            raise ValueError("Open-Meteo response exceeds size limit")
        weather = parse_cloud_forecast(response.json(), target)
    elevation = solar_elevation(target, latitude, longitude)
    return {
        "location": location_name or (DEFAULT_LOCATION["name"] if (
            abs(latitude - DEFAULT_LOCATION["latitude"]) < 0.0001
            and abs(longitude - DEFAULT_LOCATION["longitude"]) < 0.0001
        ) else "Пользовательские координаты"),
        "latitude": latitude,
        "longitude": longitude,
        "solar_elevation_degrees": round(elevation, 2),
        "darkness": darkness_label(elevation),
        **weather,
        "retrieved_at": datetime.now(timezone.utc).isoformat(),
    }
