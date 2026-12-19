"""Возобновляемый импорт месячных сводок исторических индексов в SQLite."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Callable

from solar_wind.data.database import Database
from solar_wind.data.providers.historical_indices import fetch_historical_month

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
    ) -> None:
        self.database = database
        self.fetcher = fetcher or fetch_historical_month

    def import_month(self, year: int, month: int) -> dict[str, dict[str, Any]]:
        payload = self.fetcher(year, month)
        month_key = str(payload.get("month") or f"{year:04d}-{month:02d}")
        attempted_at = str(
            payload.get("retrieved_at") or datetime.now(timezone.utc).isoformat()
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
