"""Месячный международный ряд числа солнечных пятен WDC-SILSO V2.0."""
from __future__ import annotations

from datetime import datetime, timezone
import math
from typing import Any

import httpx

from solar_wind.data.providers.network import normalize_proxy_environment

SILSO_MONTHLY_URL = "https://www.sidc.be/SILSO/DATA/SN_m_tot_V2.0.txt"
TIMEOUT = 20.0
MAX_BYTES = 4 * 1024 * 1024


def parse_monthly_sunspot_text(payload: str, year: int, month: int) -> dict[str, Any] | None:
    """Парсит официальные колонки SILSO; -1 означает отсутствие значения."""
    if not 1 <= month <= 12:
        raise ValueError("Месяц должен быть в диапазоне 1–12")
    for line in payload.splitlines():
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            continue
        fields = stripped.split()
        if len(fields) < 6:
            continue
        try:
            row_year, row_month = int(fields[0]), int(fields[1])
            value = float(fields[3])
            deviation = float(fields[4])
            observations = int(fields[5])
        except (ValueError, IndexError):
            continue
        if (row_year, row_month) != (year, month):
            continue
        if not math.isfinite(value) or value < 0 or observations <= 0:
            return None
        if not math.isfinite(deviation) or deviation < 0:
            return None
        marker = fields[6] if len(fields) > 6 else ""
        return {
            "count": observations,
            "minimum": value,
            "average": value,
            "maximum": value,
            "standard_deviation": deviation,
            "provisional": marker == "*",
            "data_marker": marker or "definitive",
        }
    return None


def fetch_sunspot_month(
    year: int, month: int, *, timeout: float = TIMEOUT,
) -> dict[str, Any]:
    """Загружает один месяц из полного официального файла SILSO V2.0."""
    if not 1749 <= year <= datetime.now(timezone.utc).year or not 1 <= month <= 12:
        raise ValueError("Месяц или год вне поддерживаемого диапазона SILSO")
    normalize_proxy_environment()
    with httpx.Client(
        timeout=httpx.Timeout(timeout, connect=min(timeout, 8.0)),
        headers={"User-Agent": "SolarWind/0.4 (WDC-SILSO monthly sunspot archive)"},
        follow_redirects=True,
    ) as client:
        with client.stream("GET", SILSO_MONTHLY_URL) as response:
            response.raise_for_status()
            chunks: list[bytes] = []
            size = 0
            for chunk in response.iter_bytes():
                size += len(chunk)
                if size > MAX_BYTES:
                    raise ValueError("Файл SILSO превышает ограничение 4 MiB")
                chunks.append(chunk)
    text = b"".join(chunks).decode("ascii", errors="strict")
    summary = parse_monthly_sunspot_text(text, year, month)
    return {
        "month": f"{year:04d}-{month:02d}",
        "retrieved_at": datetime.now(timezone.utc).isoformat(),
        "summary": summary,
        "error": None if summary else "В официальном файле SILSO нет значения за этот месяц",
    }



SILSO_SMOOTHED_MONTHLY_URL = "https://www.sidc.be/SILSO/DATA/SN_ms_tot_V2.0.txt"


def fetch_smoothed_sunspot_month(
    year: int, month: int, *, timeout: float = TIMEOUT,
) -> dict[str, Any]:
    """Загружает 13-месячное центрированное сглаженное число пятен SILSO."""
    if not 1749 <= year <= datetime.now(timezone.utc).year or not 1 <= month <= 12:
        raise ValueError("Месяц или год вне поддерживаемого диапазона SILSO")
    normalize_proxy_environment()
    with httpx.Client(
        timeout=httpx.Timeout(timeout, connect=min(timeout, 8.0)),
        headers={"User-Agent": "SolarWind/0.4 (WDC-SILSO smoothed sunspot archive)"},
        follow_redirects=True,
    ) as client:
        with client.stream("GET", SILSO_SMOOTHED_MONTHLY_URL) as response:
            response.raise_for_status()
            chunks: list[bytes] = []
            size = 0
            for chunk in response.iter_bytes():
                size += len(chunk)
                if size > MAX_BYTES:
                    raise ValueError("Файл SILSO превышает ограничение 4 MiB")
                chunks.append(chunk)
    payload = b"".join(chunks).decode("ascii", errors="strict")
    summary = parse_monthly_sunspot_text(payload, year, month)
    return {
        "month": f"{year:04d}-{month:02d}",
        "retrieved_at": datetime.now(timezone.utc).isoformat(),
        "summary": summary,
        "error": None,
        "empty_reason": None if summary else (
            "13-месячное сглаженное значение SILSO отсутствует "
            "(первые/последние 6 месяцев ряда или нет наблюдения)"
        ),
    }
