"""Данные об активных областях Солнца из ежедневных продуктов NOAA SWPC."""

from __future__ import annotations

from dataclasses import asdict, dataclass
from datetime import datetime, timezone
import math
import re
from typing import Any

import httpx

from solar_wind.data.providers.network import normalize_proxy_environment

# Текстовый SRS — ежедневный отчёт о видимых на диске областях.
URL = "https://services.swpc.noaa.gov/text/solar-regions.txt"
JSON_URL = "https://services.swpc.noaa.gov/json/solar_regions.json"

_LOCATION_RE = re.compile(r"^([NS])(\d{1,2})([EW])(\d{1,3})\*?$", re.IGNORECASE)
_SRS_DATE_RE = re.compile(
    r"^:Solar_Region_Summary:\s+(\d{4})\s+([A-Za-z]{3})\s+(\d{1,2})\s*$",
    re.MULTILINE,
)
_SRS_ROW_RE = re.compile(
    r"^\s*(\d{4})\s+([NS]\d{1,2}[EW]\d{1,3}\*?)\s+"
    r"(\d{1,3})\s+(\d{1,4})\s+(\d{1,2})\s+"
    r"(\S+)\s+(\d{1,2})\s+(\S+)\s*$",
    re.IGNORECASE,
)
_MONTHS = {
    "Jan": 1, "Feb": 2, "Mar": 3, "Apr": 4,
    "May": 5, "Jun": 6, "Jul": 7, "Aug": 8,
    "Sep": 9, "Oct": 10, "Nov": 11, "Dec": 12,
}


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
    """Возвращает (широта, CMD): восток отрицательный, запад положительный."""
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


def _empty_region(
    *,
    region: int,
    observed_date: str,
    latitude: float | None,
    longitude: float | None,
    location: str,
    area: float | None,
    spot_class: str,
    magnetic_class: str,
    number_spots: int | None,
) -> ActiveRegion:
    return ActiveRegion(
        region=region,
        observed_date=observed_date,
        latitude=latitude,
        longitude=longitude,
        location=location,
        area=area,
        spot_class=spot_class,
        magnetic_class=magnetic_class,
        number_spots=number_spots,
        c_flare_probability=None,
        m_flare_probability=None,
        x_flare_probability=None,
        proton_probability=None,
        c_xray_events=None,
        m_xray_events=None,
        x_xray_events=None,
        first_date=None,
    )


def parse_solar_region_summary(content: str) -> list[ActiveRegion]:
    """Разбирает ежедневный NOAA SRS text/solar-regions.txt.

    В SRS Location содержит широту и CMD, а колонка Lo — Carrington
    longitude. Вероятности вспышек в этом текстовом продукте не публикуются.
    """
    if not isinstance(content, str) or not content.strip():
        return []

    date_match = _SRS_DATE_RE.search(content.lstrip("\ufeff"))
    if date_match is None:
        return []

    year, month_name, day = date_match.groups()
    month = _MONTHS.get(month_name.title())
    if month is None:
        return []
    try:
        observed_date = datetime(int(year), month, int(day)).date().isoformat()
    except ValueError:
        return []

    regions: list[ActiveRegion] = []
    for line in content.splitlines():
        match = _SRS_ROW_RE.fullmatch(line)
        if match is None:
            continue

        number, location, carrington, area, _extent, spot_class, spots, mag = (
            match.groups()
        )
        position = parse_noaa_location(location)
        if position is None:
            continue
        latitude, _cmd = position
        region_number = int(number)
        if not 0 <= region_number <= 9999:
            continue

        regions.append(_empty_region(
            region=region_number,
            observed_date=observed_date,
            latitude=latitude,
            longitude=float(carrington),
            location=location,
            area=float(area),
            spot_class=spot_class,
            magnetic_class=mag,
            number_spots=int(spots),
        ))

    return sorted(regions, key=lambda item: item.region)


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
    """Загружает текущий ежедневный отчёт NOAA Solar Region Summary."""
    normalize_proxy_environment()
    with httpx.Client(
        timeout=timeout,
        headers={"User-Agent": "SolarWind/0.4"},
    ) as client:
        response = client.get(URL)
        response.raise_for_status()
        return parse_solar_region_summary(response.text)


def fetched_at_utc() -> str:
    return datetime.now(timezone.utc).isoformat()
