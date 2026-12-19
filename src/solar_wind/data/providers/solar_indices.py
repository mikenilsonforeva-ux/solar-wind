"""Оперативные солнечные и геомагнитные индексы NOAA, GFZ Potsdam и WDC Kyoto."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
import math
from typing import Any

import httpx

from solar_wind.data.providers.network import normalize_proxy_environment

NOAA = "https://services.swpc.noaa.gov"
GFZ = "https://kp.gfz.de/app/json/"
KYOTO = "https://wdc.kugi.kyoto-u.ac.jp/hapi"
TIMEOUT = 15.0


def _number(value: Any) -> float | None:
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return number if math.isfinite(number) else None


def _utc_stamp(value: Any) -> str | None:
    if not isinstance(value, str) or not value:
        return None
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone(timezone.utc).isoformat()


def parse_f107(payload: Any) -> list[dict[str, Any]]:
    """NOAA 10.7 cm flux, daily sfu."""
    if not isinstance(payload, list):
        return []
    points = []
    for row in payload:
        if not isinstance(row, dict):
            continue
        stamp = _utc_stamp(row.get("time_tag"))
        value = _number(row.get("flux"))
        if stamp is not None and value is not None and 0 < value < 1000:
            points.append({"time_tag": stamp, "flux": value})
    return _deduplicate(points, "flux")


def parse_ap(payload: Any) -> list[dict[str, Any]]:
    """GFZ Potsdam daily Ap; status is retained (definitive/nowcast)."""
    if not isinstance(payload, dict):
        return []
    times, values = payload.get("datetime"), payload.get("Ap")
    statuses = payload.get("status")
    if not isinstance(times, list) or not isinstance(values, list):
        return []
    points = []
    for index, (stamp_raw, value_raw) in enumerate(zip(times, values)):
        stamp, value = _utc_stamp(stamp_raw), _number(value_raw)
        if stamp is None or value is None or not 0 <= value <= 400:
            continue
        status = statuses[index] if isinstance(statuses, list) and index < len(statuses) else None
        points.append({"time_tag": stamp, "ap": value, "status": str(status or "unspecified")})
    return _deduplicate(points, "ap")


def parse_symh(payload: Any) -> list[dict[str, Any]]:
    """WDC Kyoto HAPI JSON for min_asysym; ignores HAPI fill values."""
    if not isinstance(payload, dict) or not isinstance(payload.get("data"), list):
        return []
    parameters = payload.get("parameters", [])
    names = [item.get("name") for item in parameters if isinstance(item, dict)]
    try:
        time_index = names.index("Time")
        value_index = names.index("symHValue")
        version_index = names.index("versionCode")
    except ValueError:
        # HAPI JSON commonly omits parameter descriptors; requested order is fixed.
        time_index, value_index, version_index = 0, 1, 2
    points = []
    for row in payload["data"]:
        if not isinstance(row, (list, tuple)) or len(row) <= max(time_index, value_index, version_index):
            continue
        stamp, value = _utc_stamp(row[time_index]), _number(row[value_index])
        version = _number(row[version_index])
        if stamp is None or value is None or value == 99999 or not -2000 <= value <= 2000:
            continue
        points.append({
            "time_tag": stamp,
            "symh": value,
            "version_code": int(version) if version is not None else None,
        })
    return _deduplicate(points, "symh")


def _deduplicate(points: list[dict[str, Any]], field: str) -> list[dict[str, Any]]:
    unique = {point["time_tag"]: point for point in points}
    return sorted(unique.values(), key=lambda point: point["time_tag"])


def fetch_solar_indices(timeout: float = TIMEOUT, *, now: datetime | None = None) -> dict[str, Any]:
    """Fetch bounded recent histories. Individual endpoint failures remain isolated."""
    normalize_proxy_environment()
    current = (now or datetime.now(timezone.utc)).astimezone(timezone.utc)
    start_day = (current - timedelta(days=30)).date().isoformat()
    end_day = current.date().isoformat()
    start_symh = (current - timedelta(hours=6)).replace(second=0, microsecond=0)
    stop_symh = current.replace(second=0, microsecond=0)
    result: dict[str, Any] = {"f107_history": [], "ap_history": [], "symh_history": [], "errors": {}}
    with httpx.Client(
        timeout=httpx.Timeout(timeout, connect=min(timeout, 6.0)),
        headers={"User-Agent": "SolarWind/0.4"},
        follow_redirects=True,
    ) as client:
        for name, url in (
            ("f107", NOAA + "/products/10cm-flux-30-day.json"),
            ("ap", GFZ),
        ):
            try:
                if name == "f107":
                    response = client.get(url)
                    response.raise_for_status()
                    result["f107_history"] = parse_f107(response.json())
                else:
                    response = client.get(url, params={
                        "start": start_day, "end": end_day, "index": "Ap",
                    })
                    response.raise_for_status()
                    result["ap_history"] = parse_ap(response.json())
            except (httpx.HTTPError, ValueError) as exc:
                result["errors"][name] = f"{type(exc).__name__}: {exc}"
        try:
            response = client.get(KYOTO + "/data", params={
                "dataset": "min_asysym",
                "start": start_symh.isoformat().replace("+00:00", "Z"),
                "stop": stop_symh.isoformat().replace("+00:00", "Z"),
                "parameters": "symHValue,versionCode",
                "format": "json",
            })
            response.raise_for_status()
            result["symh_history"] = parse_symh(response.json())
        except (httpx.HTTPError, ValueError) as exc:
            result["errors"]["symh"] = f"{type(exc).__name__}: {exc}"
    return result
