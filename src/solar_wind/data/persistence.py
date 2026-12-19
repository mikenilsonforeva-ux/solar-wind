"""Запись оперативных снимков в локальный SQLite-архив."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from solar_wind.analysis.geomagnetic import kp_to_g_scale
from solar_wind.data.database import Database
from solar_wind.models.observation import DataKind, Observation


def parse_utc(value: Any) -> datetime | None:
    """Разбирает метки NOAA вида '2026-12-19 10:01:00' и ISO с 'Z'; без пояса считается UTC."""
    if not isinstance(value, str) or not value:
        return None
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None
    return parsed.replace(tzinfo=timezone.utc) if parsed.tzinfo is None else parsed


def snapshot_to_observations(snapshot: dict[str, Any],
                             received_at: datetime | None = None) -> list[Observation]:
    received = received_at or parse_utc(snapshot.get("fetched_at")) or datetime.now(timezone.utc)
    items: list[Observation] = []

    for name, metric in (snapshot.get("metrics") or {}).items():
        observed = parse_utc(metric.get("observed_at"))
        value = metric.get("value")
        if observed is not None and value is not None:
            items.append(Observation(name, value, metric.get("unit", ""), observed, received,
                                     metric.get("source") or "NOAA SWPC"))

    for row in snapshot.get("kp_history") or []:
        observed = parse_utc(row.get("time_tag"))
        if observed is not None and row.get("kp") is not None:
            items.append(Observation("kp", row["kp"], "", observed, received, "NOAA SWPC"))
            g = kp_to_g_scale(row["kp"])
            if g is not None:
                items.append(Observation("g_scale", float(g), "", observed, received,
                                         "расчёт по Kp", DataKind.DERIVED))

    for row in snapshot.get("xray_history") or []:
        observed = parse_utc(row.get("time_tag"))
        if observed is not None and row.get("flux") is not None:
            items.append(Observation("xray", row["flux"], "Вт/м²", observed, received, "GOES"))

    for row in snapshot.get("wind_history") or []:
        observed = parse_utc(row.get("time_tag"))
        if observed is None:
            continue
        for metric, field, unit in (
            ("wind_speed", "speed", "км/с"),
            ("density", "density", "см⁻³"),
            ("temperature", "temperature", "K"),
        ):
            value = row.get(field)
            if value is not None:
                items.append(Observation(metric, value, unit, observed, received, "NOAA SWPC"))

    for row in snapshot.get("mag_history") or []:
        observed = parse_utc(row.get("time_tag"))
        if observed is None:
            continue
        for metric, field in (("bt", "bt"), ("bz", "bz")):
            value = row.get(field)
            if value is not None:
                items.append(Observation(metric, value, "нТл", observed, received, "NOAA SWPC"))

    solar_indices = snapshot.get("solar_indices") or {}
    for row in solar_indices.get("f107_history") or []:
        observed = parse_utc(row.get("time_tag"))
        value = row.get("flux")
        if observed is not None and value is not None:
            items.append(Observation("f107", value, "sfu", observed, received,
                                     "NOAA SWPC 10.7 cm flux"))
    for row in solar_indices.get("ap_history") or []:
        observed = parse_utc(row.get("time_tag"))
        value = row.get("ap")
        if observed is not None and value is not None:
            items.append(Observation("ap", value, "", observed, received,
                                     "GFZ Potsdam Ap"))
    for row in solar_indices.get("symh_history") or []:
        observed = parse_utc(row.get("time_tag"))
        value = row.get("symh")
        if observed is not None and value is not None:
            items.append(Observation("symh", value, "нТл", observed, received,
                                     "WDC Kyoto SYM-H", quality=str(row.get("version_code", ""))))

    geomagnetic = snapshot.get("geomagnetic") or {}
    for row in geomagnetic.get("dst_history") or []:
        observed = parse_utc(row.get("time_tag"))
        if observed is not None and row.get("dst") is not None:
            items.append(Observation("dst", row["dst"], "нТл", observed, received, "Kyoto WDC"))
    return items


def persist_snapshot(database: Database, snapshot: dict[str, Any]) -> int:
    """Сохраняет наблюдения снимка; возвращает число переданных строк (дубликаты сворачиваются upsert-ом)."""
    items = snapshot_to_observations(snapshot)
    database.save_observations(items)
    return len(items)
