"""Возобновляемый импорт месячных сводок исторических индексов в SQLite."""

from __future__ import annotations

from collections.abc import Callable
from datetime import UTC, datetime
from typing import Any

from solar_wind.data.database import Database
from solar_wind.data.providers.historical_indices import fetch_historical_month
from solar_wind.data.providers.silso import fetch_smoothed_sunspot_month, fetch_sunspot_month

_INDEXES = {
    "f107": ("F10.7", "GFZ Potsdam Fobs"),
    "ap": ("Ap", "GFZ Potsdam Ap"),
    "symh": ("SYM-H", "WDC Kyoto SYM-H"),
}


class HistoricalIndexArchive:
    """Импортирует по одному месяцу; ошибки одного ряда не блокируют остальные."""

    def __init__(
        self, database: Database, *,
        fetcher: Callable[[int, int], dict[str, Any]] | None = None,
        sunspot_fetcher: Callable[[int, int], dict[str, Any]] | None = None,
        smoothed_sunspot_fetcher: Callable[[int, int], dict[str, Any]] | None = None,
    ) -> None:
        self.database = database
        self.fetcher = fetcher or fetch_historical_month
        self.sunspot_fetcher = sunspot_fetcher or fetch_sunspot_month
        self.smoothed_sunspot_fetcher = smoothed_sunspot_fetcher or fetch_smoothed_sunspot_month

    def import_month(self, year: int, month: int) -> dict[str, dict[str, Any]]:
        payload = self.fetcher(year, month)
        month_key = str(payload.get("month") or f"{year:04d}-{month:02d}")
        attempted_at = str(
            payload.get("retrieved_at") or datetime.now(UTC).isoformat()
        )
        errors = payload.get("errors") or {}
        outcomes: dict[str, dict[str, Any]] = {}
        for key, (metric, source) in _INDEXES.items():
            summary = payload.get(key)
            error = errors.get(key)
            status = "imported" if summary else "error" if error else "empty"
            self.database.save_historical_month_result(
                month=month_key,
                metric=metric,
                source=source,
                summary=summary,
                status=status,
                attempted_at=attempted_at,
                error=str(error) if error else None,
            )
            outcomes[key] = {"status": status, "summary": summary, "error": error}
        try:
            sunspots = self.sunspot_fetcher(year, month)
            sunspot_summary = sunspots.get("summary")
            sunspot_error = sunspots.get("error")
            sunspot_status = (
                "imported" if sunspot_summary
                else "error" if sunspot_error else "empty"
            )
            self.database.save_historical_month_result(
                month=str(sunspots.get("month") or month_key),
                metric="Sunspot Number",
                source="WDC-SILSO International Sunspot Number V2.0",
                summary=sunspot_summary,
                status=sunspot_status,
                attempted_at=str(sunspots.get("retrieved_at") or attempted_at),
                error=str(sunspot_error) if sunspot_error else None,
            )
            outcomes["sunspots"] = {
                "status": sunspot_status, "summary": sunspot_summary,
                "error": sunspot_error,
            }
        except Exception as exc:
            message = f"{type(exc).__name__}: {exc}"
            self.database.save_historical_month_result(
                month=month_key, metric="Sunspot Number",
                source="WDC-SILSO International Sunspot Number V2.0",
                summary=None, status="error", attempted_at=attempted_at,
                error=message,
            )
            outcomes["sunspots"] = {
                "status": "error", "summary": None, "error": message,
            }
        try:
            smoothed = self.smoothed_sunspot_fetcher(year, month)
            smoothed_summary = smoothed.get("summary")
            smoothed_error = smoothed.get("error")
            smoothed_status = (
                "imported" if smoothed_summary
                else "error" if smoothed_error else "empty"
            )
            self.database.save_historical_month_result(
                month=str(smoothed.get("month") or month_key),
                metric="Sunspot Number (13-month smoothed)",
                source="WDC-SILSO 13-month smoothed International Sunspot Number V2.0",
                summary=smoothed_summary,
                status=smoothed_status,
                attempted_at=str(smoothed.get("retrieved_at") or attempted_at),
                error=str(smoothed_error) if smoothed_error else None,
            )
            outcomes["smoothed_sunspots"] = {
                "status": smoothed_status, "summary": smoothed_summary,
                "error": smoothed_error,
            }
        except Exception as exc:
            message = f"{type(exc).__name__}: {exc}"
            self.database.save_historical_month_result(
                month=month_key, metric="Sunspot Number (13-month smoothed)",
                source="WDC-SILSO 13-month smoothed International Sunspot Number V2.0",
                summary=None, status="error", attempted_at=attempted_at,
                error=message,
            )
            outcomes["smoothed_sunspots"] = {
                "status": "error", "summary": None, "error": message,
            }
        return outcomes

    def import_range(
        self, start_year: int, start_month: int, end_year: int, end_month: int,
        *, max_months: int = 24,
    ) -> list[dict[str, Any]]:
        """Последовательно импортирует ограниченный диапазон; повторный запуск безопасен."""
        if not (1 <= start_month <= 12 and 1 <= end_month <= 12):
            raise ValueError("Месяц должен быть в диапазоне 1–12")
        start = start_year * 12 + start_month - 1
        end = end_year * 12 + end_month - 1
        count = end - start + 1
        if count <= 0 or count > max(1, min(int(max_months), 24)):
            raise ValueError("Диапазон должен содержать от 1 до 24 месяцев")
        results = []
        for offset in range(count):
            absolute = start + offset
            year, month0 = divmod(absolute, 12)
            month = month0 + 1
            results.append({
                "month": f"{year:04d}-{month:02d}",
                "indices": self.import_month(year, month),
            })
        return results
