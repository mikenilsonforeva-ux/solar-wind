"""Адаптер оперативных продуктов NOAA SWPC."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
import math
from typing import Any

import httpx

BASE = "https://services.swpc.noaa.gov"
ENDPOINTS = {
    "mag": "/json/rtsw/rtsw_mag_1m.json",
    "wind": "/json/rtsw/rtsw_wind_1m.json",
    "kp": "/products/noaa-planetary-k-index.json",
    "xray": "/json/goes/primary/xrays-1-day.json",
    "flares": "/json/goes/primary/xray-flares-7-day.json",
}


WIND_HISTORY_POINTS = 720  # последние 12 часов при шаге 1 мин


@dataclass(frozen=True, slots=True)
class LiveMetric:
    value: float | None
    unit: str
    observed_at: str | None
    source: str
    detail: str = ""


@dataclass(frozen=True, slots=True)
class LiveSnapshot:
    fetched_at: str
    metrics: dict[str, LiveMetric]
    errors: dict[str, str]
    kp_history: list[dict[str, Any]]
    xray_history: list[dict[str, Any]]
    flare_events: list[dict[str, Any]]
    wind_history: list[dict[str, Any]] = field(default_factory=list)
    mag_history: list[dict[str, Any]] = field(default_factory=list)

    def as_dict(self) -> dict[str, Any]:
        return {
            "fetched_at": self.fetched_at,
            "metrics": {key: asdict(value) for key, value in self.metrics.items()},
            "errors": self.errors,
            "kp_history": self.kp_history,
            "xray_history": self.xray_history,
            "flare_events": self.flare_events,
            "wind_history": self.wind_history,
            "mag_history": self.mag_history,
        }


def _number(value: Any) -> float | None:
    try:
        result = float(value)
    except (TypeError, ValueError):
        return None
    return result if math.isfinite(result) else None


def _timestamp(row: dict[str, Any]) -> str | None:
    value = row.get("time_tag") or row.get("time_tag_utc") or row.get("timestamp")
    return value if isinstance(value, str) and value else None


def _latest(rows: Any, *, active_first: bool = True) -> dict[str, Any] | None:
    if not isinstance(rows, list):
        return None
    valid = [row for row in rows if isinstance(row, dict) and _timestamp(row)]
    if not valid:
        return None
    active = [row for row in valid if row.get("active") is True]
    candidates = (active or valid) if active_first else valid
    return max(candidates, key=lambda row: _timestamp(row) or "")


def _metric(row: dict[str, Any] | None, fields: tuple[str, ...], unit: str,
            source_name: str, detail: str = "") -> LiveMetric:
    if row is None:
        return LiveMetric(None, unit, None, source_name, detail)
    value = next((_number(row.get(field)) for field in fields
                  if _number(row.get(field)) is not None), None)
    source = str(row.get("source") or row.get("satellite") or source_name)
    return LiveMetric(value, unit, _timestamp(row), source, detail)


def flare_class(flux: float | None) -> str:
    """Оценка класса по потоку GOES 0.1–0.8 нм."""
    if flux is None or flux <= 0:
        return "Нет данных"
    if flux < 1e-8:
        return "<A1"
    letters = ("A", "B", "C", "M", "X")
    index = min(max(int(math.floor(math.log10(flux))) + 8, 0), 4)  # 1e-8 -> A
    threshold = 10.0 ** (index - 8)
    ratio = round(flux / threshold, 1)
    # Защита от артефактов округления: 9.96e-6 -> C10.0, а должно быть M1.0.
    if ratio >= 10.0 and index < 4:
        index += 1
        ratio = 1.0
    return f"{letters[index]}{ratio:.1f}"


def _history(rows: Any, fields: dict[str, tuple[str, ...]], limit: int) -> list[dict[str, Any]]:
    """Ряд 1-минутных значений активного спутника; пропуски остаются None."""
    if not isinstance(rows, list):
        return []
    valid = [row for row in rows if isinstance(row, dict) and _timestamp(row)]
    active = [row for row in valid if row.get("active") is True]
    ordered = sorted(active or valid, key=lambda row: _timestamp(row) or "")
    result = []
    for row in ordered[-limit:]:
        point: dict[str, Any] = {"time_tag": _timestamp(row)}
        for name, candidates in fields.items():
            point[name] = next(
                (v for v in (_number(row.get(c)) for c in candidates) if v is not None), None
            )
        result.append(point)
    return result


def parse_flare_events(rows: Any) -> list[dict[str, Any]]:
    """Нормализует официальный семидневный каталог вспышек GOES."""
    if not isinstance(rows, list):
        return []
    events = []
    for row in rows:
        if not isinstance(row, dict):
            continue
        begin = row.get("begin_time")
        peak = row.get("max_time")
        end = row.get("end_time")
        peak_flux = _number(row.get("max_xrlong"))
        if not all(isinstance(value, str) and value for value in (begin, peak, end)):
            continue
        events.append({
            "begin_time": begin,
            "begin_class": str(row.get("begin_class") or "—"),
            "max_time": peak,
            "max_class": str(row.get("max_class") or "—"),
            "max_xrlong": peak_flux,
            "end_time": end,
            "end_class": str(row.get("end_class") or "—"),
            "satellite": str(row.get("satellite") or "—"),
        })
    return sorted(events, key=lambda event: event["max_time"], reverse=True)


def parse_live_payloads(payloads: dict[str, Any], *, fetched_at: datetime | None = None,
                        errors: dict[str, str] | None = None) -> LiveSnapshot:
    """Преобразует ответы SWPC в единый набор актуальных показателей."""
    now = fetched_at or datetime.now(timezone.utc)
    stamp = now.astimezone(timezone.utc).isoformat()
    mag_rows = payloads.get("mag", [])
    wind_rows = payloads.get("wind", [])
    kp_rows = payloads.get("kp", [])
    xray_rows = payloads.get("xray", [])

    mag = _latest(mag_rows)
    wind = _latest(wind_rows)
    kp = _latest(kp_rows, active_first=False)
    xray_channel = [
        row for row in xray_rows
        if isinstance(row, dict) and row.get("energy") == "0.1-0.8nm"
    ] if isinstance(xray_rows, list) else []
    xray = _latest(xray_channel or xray_rows, active_first=False)

    metrics = {
        "wind_speed": _metric(wind, ("proton_speed", "speed"), "км/с", "NOAA SWPC"),
        "density": _metric(wind, ("proton_density", "density"), "см⁻³", "NOAA SWPC"),
        "temperature": _metric(wind, ("proton_temperature", "temperature"), "K", "NOAA SWPC"),
        "bt": _metric(mag, ("bt", "bt_gsm"), "нТл", "NOAA SWPC", "Полное поле IMF"),
        "bz": _metric(mag, ("bz_gsm", "bz"), "нТл", "NOAA SWPC", "Компонента GSM"),
        "kp": _metric(kp, ("Kp", "kp"), "", "NOAA SWPC"),
        "xray": _metric(xray, ("flux",), "Вт/м²", "GOES"),
    }
    clean_kp = []
    if isinstance(kp_rows, list):
        for row in kp_rows:
            if isinstance(row, dict):
                value = _number(row.get("Kp", row.get("kp")))
                if value is not None and 0 <= value <= 9:
                    clean_kp.append({"time_tag": _timestamp(row), "kp": value})
    clean_xray = []
    if isinstance(xray_rows, list):
        for row in xray_rows[-3000:]:
            if isinstance(row, dict) and row.get("energy") in (None, "0.1-0.8nm"):
                value = _number(row.get("flux"))
                if value is not None and value > 0:
                    clean_xray.append({"time_tag": _timestamp(row), "flux": value})
    return LiveSnapshot(
        stamp, metrics, errors or {}, clean_kp, clean_xray,
        parse_flare_events(payloads.get("flares", [])),
        wind_history=_history(wind_rows, {
            "speed": ("proton_speed", "speed"),
            "density": ("proton_density", "density"),
            "temperature": ("proton_temperature", "temperature"),
        }, WIND_HISTORY_POINTS),
        mag_history=_history(mag_rows, {
            "bt": ("bt", "bt_gsm"), "bz": ("bz_gsm", "bz"),
        }, WIND_HISTORY_POINTS),
    )


def fetch_live_snapshot(timeout: float = 12.0) -> LiveSnapshot:
    """Получает пять независимых продуктов NOAA; сбой одного не отменяет остальные."""
    payloads: dict[str, Any] = {}
    errors: dict[str, str] = {}
    with httpx.Client(timeout=timeout, headers={"User-Agent": "SolarWind/0.3"}) as client:
        for name, path in ENDPOINTS.items():
            try:
                response = client.get(BASE + path)
                response.raise_for_status()
                payloads[name] = response.json()
            except (httpx.HTTPError, ValueError) as exc:
                errors[name] = str(exc)
    return parse_live_payloads(payloads, errors=errors)
