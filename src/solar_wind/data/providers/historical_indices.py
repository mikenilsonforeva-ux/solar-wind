"""Месячные сводки многолетних индексов из GFZ Potsdam и WDC Kyoto.

SYM-H исходно запрашивается с минутным разрешением, но в архив приложения
передаются только статистики месяца. Это сохраняет научно значимые экстремумы
и объём выборки, не раздувая SQLite десятками миллионов минутных строк.
"""

from __future__ import annotations

from collections import Counter
from datetime import date, datetime, timedelta, timezone
import json
import math
from typing import Any

import httpx

from solar_wind.data.providers.network import normalize_proxy_environment
from solar_wind.data.providers.solar_indices import parse_symh

GFZ_URL = "https://kp.gfz.de/app/json/"
KYOTO_URL = "https://wdc.kugi.kyoto-u.ac.jp/hapi/data"
TIMEOUT = 30.0
MAX_HAPI_BYTES = 16 * 1024 * 1024
MAX_MONTH_DAYS = 31


def _utc(value: Any) -> str | None:
    if not isinstance(value, str) or not value:
        return None
    try:
        stamp = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None
    if stamp.tzinfo is None:
        stamp = stamp.replace(tzinfo=timezone.utc)
    return stamp.astimezone(timezone.utc).isoformat()


def parse_gfz_series(payload: Any, field: str, output_field: str) -> list[dict[str, Any]]:
    """Разбирает GFZ JSON API, сохраняя статус обработки каждой точки."""
    if not isinstance(payload, dict):
        return []
    times = payload.get("datetime")
    values = payload.get(field)
    statuses = payload.get("status")
    if not isinstance(times, list) or not isinstance(values, list):
        return []
    points: dict[str, dict[str, Any]] = {}
    for index, (raw_time, raw_value) in enumerate(zip(times, values)):
        stamp = _utc(raw_time)
        try:
            value = float(raw_value)
        except (TypeError, ValueError):
            continue
        if stamp is None or not math.isfinite(value):
            continue
        if output_field == "ap" and not 0 <= value <= 400:
            continue
        if output_field == "f107" and not 0 < value < 1000:
            continue
        status = statuses[index] if isinstance(statuses, list) and index < len(statuses) else None
        points[stamp] = {
            "time_tag": stamp,
            output_field: value,
            "status": str(status or "unspecified"),
        }
    return [points[key] for key in sorted(points)]


def _monthly_summary(
    points: list[dict[str, Any]], field: str, *, status_field: str | None = None,
) -> dict[str, Any] | None:
    values = [float(row[field]) for row in points if isinstance(row.get(field), (int, float))
              and math.isfinite(float(row[field]))]
    if not values:
        return None
    result: dict[str, Any] = {
        "count": len(values),
        "minimum": min(values),
        "average": sum(values) / len(values),
        "maximum": max(values),
    }
    if status_field:
        result["status_counts"] = dict(Counter(
            str(row.get(status_field) or "unspecified") for row in points
            if isinstance(row.get(field), (int, float))
        ))
    return result


def _next_month(year: int, month: int) -> date:
    return date(year + (month == 12), 1 if month == 12 else month + 1, 1)


def _read_limited(response: httpx.Response, limit: int) -> bytes:
    chunks: list[bytes] = []
    total = 0
    for chunk in response.iter_bytes():
        total += len(chunk)
        if total > limit:
            raise ValueError(f"Ответ HAPI превышает ограничение {limit} байт")
        chunks.append(chunk)
    return b"".join(chunks)


def fetch_historical_month(
    year: int, month: int, *, timeout: float = TIMEOUT,
) -> dict[str, Any]:
    """Загружает одну календарную сводку; сбои источников изолированы.

    GFZ Ap и Fobs передаются как ежедневные ряды. WDC SYM-H загружается
    поминутно, затем агрегируется локально. Пустые ряды остаются пустыми.
    """
    current = datetime.now(timezone.utc).date()
    if not 1 <= month <= 12 or not 1932 <= year <= current.year:
        raise ValueError("Месяц или год вне поддерживаемого диапазона")
    if (year, month) > (current.year, current.month):
        raise ValueError("Нельзя запрашивать ещё не наступивший календарный месяц")
    start = date(year, month, 1)
    stop = _next_month(year, month)
    if (stop - start).days > MAX_MONTH_DAYS:
        raise ValueError("Слишком большой диапазон")
    start_text = start.isoformat() + "T00:00:00Z"
    stop_text = stop.isoformat() + "T00:00:00Z"
    result: dict[str, Any] = {
        "month": f"{year:04d}-{month:02d}",
        "retrieved_at": datetime.now(timezone.utc).isoformat(),
        "f107": None,
        "ap": None,
        "symh": None,
        "errors": {},
    }
    normalize_proxy_environment()
    with httpx.Client(
        timeout=httpx.Timeout(timeout, connect=min(timeout, 8.0)),
        headers={"User-Agent": "SolarWind/0.4 (historical-index archive)"},
        follow_redirects=True,
    ) as client:
        for index_name, field, output_field in (
            ("f107", "Fobs", "f107"),
            ("ap", "Ap", "ap"),
        ):
            try:
                response = client.get(GFZ_URL, params={
                    "start": start.isoformat(),
                    "end": (stop - timedelta(days=1)).isoformat(),
                    "index": field,
                })
                response.raise_for_status()
                payload = response.json()
                if not isinstance(payload, dict) or not isinstance(payload.get("datetime"), list) or not isinstance(payload.get(field), list):
                    raise ValueError(f"Некорректная структура GFZ для {field}")
                if len(payload["datetime"]) != len(payload[field]):
                    raise ValueError(f"Несовпадающая длина времён и значений GFZ для {field}")
                points = parse_gfz_series(payload, field, output_field)
                result[output_field] = _monthly_summary(points, output_field, status_field="status")
            except (httpx.HTTPError, ValueError, json.JSONDecodeError) as exc:
                result["errors"][index_name] = f"{type(exc).__name__}: {exc}"
        try:
            with client.stream("GET", KYOTO_URL, params={
                "dataset": "min_asysym",
                "start": start_text,
                "stop": stop_text,
                "parameters": "symHValue,versionCode",
                "format": "json",
            }) as response:
                response.raise_for_status()
                payload = json.loads(_read_limited(response, MAX_HAPI_BYTES))
            if not isinstance(payload, dict) or not isinstance(payload.get("data"), list):
                raise ValueError("Некорректная структура WDC Kyoto HAPI")
            points = parse_symh(payload)
            result["symh"] = _monthly_summary(
                points, "symh", status_field="version_code",
            )
        except (httpx.HTTPError, ValueError, json.JSONDecodeError) as exc:
            result["errors"]["symh"] = f"{type(exc).__name__}: {exc}"
    return result
