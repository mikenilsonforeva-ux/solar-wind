"""Возобновляемый импорт месячных сводок исторических индексов."""

from __future__ import annotations

from datetime import date, datetime, timezone
from typing import Callable

from solar_wind.data.database import Database
from solar_wind.data.providers.historical_indices import fetch_historical_month

METRICS = ("f107", "ap", "symh")


def iter_months(start_year: int, end_year: int, *, today: date | None = None):
    current = today or datetime.now(timezone.utc).date()
    if not 1932 <= start_year <= end_year <= current.year:
        raise ValueError("Годы должны находиться в диапазоне 1932 — текущий год")
    for year in range(start_year, end_year + 1):
        final_month = current.month if year == current.year else 12
        for month in range(1, final_month + 1):
            yield f"{year:04d}-{month:02d}"


def import_historical_range(
    database: Database,
    start_year: int,
    end_year: int,
    *,
    progress: Callable[[dict], None] | None = None,
    is_cancelled: Callable[[], bool] | None = None,
    fetch_month: Callable[[int, int], dict] = fetch_historical_month,
) -> dict:
    """Импортирует по одному месяцу; успешные/пустые источники пропускаются при возобновлении."""
    months = list(iter_months(start_year, end_year))
    known = database.historical_import_state(months[0], months[-1])
    summary = {"total_months": len(months), "downloaded": 0, "skipped": 0,
               "with_errors": 0, "cancelled": False}
    for index, month in enumerate(months, start=1):
        if is_cancelled and is_cancelled():
            summary["cancelled"] = True
            break
        if all(known.get((month, metric)) in ("available", "empty") for metric in METRICS):
            summary["skipped"] += 1
            if progress:
                progress({"month": month, "index": index, **summary, "state": "already-complete"})
            continue
        year, month_number = (int(part) for part in month.split("-"))
        try:
            result = fetch_month(year, month_number)
            if result.get("month") != month:
                raise ValueError("Провайдер вернул другой календарный месяц")
            database.save_historical_month(result)
        except Exception as exc:  # noqa: BLE001 - один месяц не должен останавливать архив
            failed = {
                "month": month,
                "retrieved_at": datetime.now(timezone.utc).isoformat(),
                "f107": None, "ap": None, "symh": None,
                "errors": {metric: f"{type(exc).__name__}: {exc}" for metric in METRICS},
            }
            database.save_historical_month(failed)
        current = {
            (row["month"], row["metric"]): row["state"]
            for row in database.list_historical_monthly_indices(
                start_month=month, end_month=month, limit=10,
            )
        }
        if any(current.get((month, metric)) == "error" for metric in METRICS):
            summary["with_errors"] += 1
        else:
            summary["downloaded"] += 1
        if progress:
            progress({"month": month, "index": index, **summary, "state": "processed"})
    return summary
