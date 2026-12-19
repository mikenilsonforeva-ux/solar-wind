"""Геомагнитные продукты NOAA SWPC: Dst (Kyoto), шкалы NOAA и предупреждения."""

from __future__ import annotations

import math
import re
from typing import Any

import httpx

BASE = "https://services.swpc.noaa.gov"
ENDPOINTS = {
    "dst": "/products/kyoto-dst.json",
    "scales": "/products/noaa-scales.json",
    "alerts": "/products/alerts.json",
}
_HEADLINE_RE = re.compile(
    r"^(EXTENDED WARNING|CANCEL WARNING|ALERT|WARNING|WATCH|SUMMARY|CONTINUED ALERT):\s*(.+)$",
    re.IGNORECASE,
)


def _number(value: Any) -> float | None:
    try:
        result = float(value)
    except (TypeError, ValueError):
        return None
    return result if math.isfinite(result) else None


def parse_dst(payload: Any) -> list[dict[str, Any]]:
    """Dst, нТл. Поддерживает массив массивов с заголовком и массив словарей."""
    if not isinstance(payload, list):
        return []
    result = []
    for row in payload:
        if isinstance(row, dict):
            stamp, value = row.get("time_tag"), _number(row.get("dst"))
        elif isinstance(row, (list, tuple)) and len(row) >= 2:
            stamp, value = row[0], _number(row[1])
        else:
            continue
        if isinstance(stamp, str) and stamp and value is not None:
            result.append({"time_tag": stamp, "dst": value})
    return sorted(result, key=lambda item: item["time_tag"])


def parse_scales(payload: Any) -> dict[str, Any]:
    """Текущие и ожидаемые шкалы NOAA R/S/G. Ключ "0" — текущие сутки."""
    if not isinstance(payload, dict):
        return {}

    def level(block: Any) -> int | None:
        scale = block.get("Scale") if isinstance(block, dict) else None
        number = _number(scale)
        return int(number) if number is not None and 0 <= number <= 5 else None

    result: dict[str, Any] = {}
    for key, name in (("-1", "yesterday"), ("0", "current"), ("1", "day1"),
                      ("2", "day2"), ("3", "day3")):
        entry = payload.get(key)
        if isinstance(entry, dict):
            result[name] = {
                "date": entry.get("DateStamp"),
                "time": entry.get("TimeStamp"),
                "R": level(entry.get("R")),
                "S": level(entry.get("S")),
                "G": level(entry.get("G")),
            }
    return result


def parse_alerts(payload: Any, limit: int = 30) -> list[dict[str, str]]:
    """Краткий список предупреждений: время выпуска, код продукта и заголовок."""
    if not isinstance(payload, list):
        return []
    alerts = []
    for row in payload:
        if not isinstance(row, dict):
            continue
        issued = row.get("issue_datetime")
        message = row.get("message")
        if not isinstance(issued, str) or not isinstance(message, str):
            continue
        headline = ""
        for line in message.replace("\r", "").split("\n"):
            match = _HEADLINE_RE.match(line.strip())
            if match:
                headline = f"{match.group(1).upper()}: {match.group(2)}"
                break
        if not headline:
            headline = next((line.strip() for line in message.split("\n") if line.strip()), "—")
        alerts.append({
            "issued": issued,
            "product_id": str(row.get("product_id") or "—"),
            "headline": headline,
        })
    return sorted(alerts, key=lambda item: item["issued"], reverse=True)[:limit]


def parse_geomagnetic(payloads: dict[str, Any], errors: dict[str, str] | None = None) -> dict:
    return {
        "dst_history": parse_dst(payloads.get("dst")),
        "scales": parse_scales(payloads.get("scales")),
        "alerts": parse_alerts(payloads.get("alerts")),
        "errors": errors or {},
    }


def fetch_geomagnetic(timeout: float = 12.0) -> dict:
    """Три независимых продукта; сбой одного не отменяет остальные."""
    payloads: dict[str, Any] = {}
    errors: dict[str, str] = {}
    with httpx.Client(timeout=timeout, headers={"User-Agent": "SolarWind/0.4"}) as client:
        for name, path in ENDPOINTS.items():
            try:
                response = client.get(BASE + path)
                response.raise_for_status()
                payloads[name] = response.json()
            except (httpx.HTTPError, ValueError) as exc:
                errors[name] = str(exc)
    return parse_geomagnetic(payloads, errors)
