"""Данные об активных областях Солнца из NOAA SWPC."""

from __future__ import annotations

from dataclasses import asdict, dataclass
from datetime import datetime, timezone
import math
import re
from typing import Any

import httpx

URL = "https://services.swpc.noaa.gov/json/solar_regions.json"
_LOCATION_RE = re.compile(r"^([NS])(\d{1,2})([EW])(\d{1,3})\*?$", re.IGNORECASE)


@dataclass(frozen=True, slots=True)
class ActiveRegion:
    region: int
    observed_date: str
    latitude: float | None
    longitude: float | None
    location: str
    area: float | None
    spot_class: str
    magnetic_class: str
    number_spots: int | None
    c_flare_probability: float | None
    m_flare_probability: float | None
    x_flare_probability: float | None
    proton_probability: float | None
    c_xray_events: int | None
    m_xray_events: int | None
    x_xray_events: int | None
    first_date: str | None

    @property
    def nasa_region_number(self) -> int:
        """Пятизначный номер, используемый NASA DONKI."""
        return self.region + 10_000

    def as_dict(self) -> dict[str, Any]:
        result = asdict(self)
        result["nasa_region_number"] = self.nasa_region_number
        return result


def _number(value: Any) -> float | None:
    try:
        result = float(value)
    except (TypeError, ValueError):
        return None
    return result if math.isfinite(result) else None


def _integer(value: Any) -> int | None:
    number = _number(value)
    return int(number) if number is not None else None


def parse_noaa_location(value: Any) -> tuple[float, float] | None:
    """Возвращает (широта, CMD): восток отрицательный, запад положительный.

    NOAA поле longitude — Carrington longitude, а не долгота от центрального
    меридиана. Для положения на видимом диске используется поле location.
    """
    if not isinstance(value, str):
        return None
    match = _LOCATION_RE.fullmatch(value.strip())
    if match is None:
        return None

    lat_hemi, lat_value, cmd_hemi, cmd_value = match.groups()
    latitude = float(lat_value) * (1.0 if lat_hemi.upper() == "N" else -1.0)
    cmd = float(cmd_value) * (1.0 if cmd_hemi.upper() == "W" else -1.0)
    if abs(latitude) > 90 or abs(cmd) > 180:
        return None
    return latitude, cmd


def latest_active_regions(
    regions: list[ActiveRegion],
) -> list[ActiveRegion]:
    """Оставляет последнюю запись каждого NOAA-региона без потери истории."""
    latest: dict[int, ActiveRegion] = {}
    for item in regions:
        previous = latest.get(item.region)
        if previous is None or item.observed_date >= previous.observed_date:
            latest[item.region] = item
    return sorted(latest.values(), key=lambda item: item.region)


def parse_active_regions(payload: Any) -> list[ActiveRegion]:
    """Преобразует JSON NOAA в проверенный список активных областей."""
    if not isinstance(payload, list):
        return []

    regions: list[ActiveRegion] = []
    for row in payload:
        if not isinstance(row, dict):
            continue

        region = _integer(row.get("region"))
        observed_date = row.get("observed_date")
        if region is None or not 0 <= region <= 9999:
            continue
        if not isinstance(observed_date, str) or not observed_date:
            continue

        regions.append(ActiveRegion(
            region=region,
            observed_date=observed_date,
            latitude=_number(row.get("latitude")),
            longitude=_number(row.get("longitude")),
            location=str(row.get("location") or "—"),
            area=_number(row.get("area")),
            spot_class=str(row.get("spot_class") or "—"),
            magnetic_class=str(row.get("mag_class") or "—"),
            number_spots=_integer(row.get("number_spots")),
            c_flare_probability=_number(row.get("c_flare_probability")),
            m_flare_probability=_number(row.get("m_flare_probability")),
            x_flare_probability=_number(row.get("x_flare_probability")),
            proton_probability=_number(row.get("proton_probability")),
            c_xray_events=_integer(row.get("c_xray_events")),
            m_xray_events=_integer(row.get("m_xray_events")),
            x_xray_events=_integer(row.get("x_xray_events")),
            first_date=(
                row.get("first_date")
                if isinstance(row.get("first_date"), str) else None
            ),
        ))

    return sorted(regions, key=lambda item: (item.region, item.observed_date))


def match_donki_region(
    region: int | None,
    active_regions: list[ActiveRegion],
) -> ActiveRegion | None:
    """Связывает NASA activeRegionNum с четырёхзначным номером NOAA."""
    if region is None:
        return None
    return next(
        (item for item in active_regions
         if item.nasa_region_number == region),
        None,
    )


def fetch_active_regions(timeout: float = 20.0) -> list[ActiveRegion]:
    """Загружает текущую ежедневную сводку активных областей NOAA."""
    with httpx.Client(
        timeout=timeout,
        headers={"User-Agent": "SolarWind/0.4"},
    ) as client:
        response = client.get(URL)
        response.raise_for_status()
        return parse_active_regions(response.json())


def fetched_at_utc() -> str:
    return datetime.now(timezone.utc).isoformat()
