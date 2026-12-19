"""Сопоставление прогноза прибытия CME с последующими измерениями.

Результат описывает временное совпадение и изменения измеряемых рядов,
но не доказывает, что конкретный CME вызвал эти изменения.
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from statistics import median
from typing import Any

WINDOW_HOURS = 6
MIN_SAMPLES = 3


def _time(value: Any) -> datetime | None:
    if not isinstance(value, str) or not value:
        return None
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
        if parsed.tzinfo is None:
            parsed = parsed.replace(tzinfo=timezone.utc)
        return parsed.astimezone(timezone.utc)
    except ValueError:
        return None


def _series(rows: Any, field: str) -> list[tuple[datetime, float]]:
    result = []
    if not isinstance(rows, list):
        return result
    for row in rows:
        if not isinstance(row, dict):
            continue
        stamp = _time(row.get("time_tag"))
        try:
            value = float(row.get(field))
        except (TypeError, ValueError):
            continue
        if stamp is not None and value == value and abs(value) != float("inf"):
            result.append((stamp, value))
    return sorted(result)


def _delta(
    rows: list[tuple[datetime, float]], arrival: datetime, *, minimum: int = MIN_SAMPLES
) -> dict[str, Any] | None:
    before_start = arrival - timedelta(hours=WINDOW_HOURS)
    after_end = arrival + timedelta(hours=WINDOW_HOURS)
    before = [value for stamp, value in rows if before_start <= stamp < arrival]
    after = [value for stamp, value in rows if arrival <= stamp <= after_end]
    if len(before) < minimum or len(after) < minimum:
        return None
    before_median, after_median = median(before), median(after)
    return {
        "before": before_median,
        "after": after_median,
        "delta": after_median - before_median,
        "before_count": len(before),
        "after_count": len(after),
    }


def assess_cme_impacts(
    cmes: list[dict[str, Any]] | None,
    *,
    wind_history: list[dict[str, Any]] | None = None,
    mag_history: list[dict[str, Any]] | None = None,
    kp_history: list[dict[str, Any]] | None = None,
    dst_history: list[dict[str, Any]] | None = None,
    now: datetime | None = None,
) -> list[dict[str, Any]]:
    """Compare 6-hour pre/post medians around DONKI Enlil shock-arrival estimates."""
    now = (now or datetime.now(timezone.utc)).astimezone(timezone.utc)
    wind_history, mag_history = wind_history or [], mag_history or []
    kp_history, dst_history = kp_history or [], dst_history or []
    series = {
        "speed_km_s": _series(wind_history, "speed"),
        "density_cm3": _series(wind_history, "density"),
        "bt_nt": _series(mag_history, "bt"),
        "bz_gsm_nt": _series(mag_history, "bz"),
        "kp": _series(kp_history, "kp"),
        "dst_nt": _series(dst_history, "dst"),
    }
    results = []
    for cme in cmes or []:
        if not isinstance(cme, dict):
            continue
        arrival = _time(cme.get("forecast_arrival"))
        item: dict[str, Any] = {
            "cme_id": str(cme.get("id") or "—"),
            "forecast_arrival": cme.get("forecast_arrival"),
            "earth_directed_model": cme.get("earth_directed_model") is True,
            "status": "insufficient_history",
            "comparisons": {},
            "window_hours": WINDOW_HOURS,
        }
        if not item["earth_directed_model"]:
            item["status"] = "not_marked_earth_directed_by_enlil"
        elif arrival is None:
            item["status"] = "no_earth_arrival_estimate"
        elif arrival > now:
            item["status"] = "arrival_pending"
        elif arrival < now - timedelta(hours=WINDOW_HOURS * 2):
            item["status"] = "outside_recent_wind_history"
        else:
            for name, points in series.items():
                minimum = 2 if name in {"kp", "dst_nt"} else MIN_SAMPLES
                comparison = _delta(points, arrival, minimum=minimum)
                if comparison is not None:
                    item["comparisons"][name] = comparison
            if any(name in item["comparisons"] for name in ("speed_km_s", "bt_nt", "bz_gsm_nt")):
                item["status"] = "comparison_available"
        results.append(item)
    return results
