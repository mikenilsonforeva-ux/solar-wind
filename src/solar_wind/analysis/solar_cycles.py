"""Сопоставление месячных индексов по фазе солнечного цикла.

Опорные минимумы взяты из таблицы WDC-SILSO (13-месячное сглаживание).
Сопоставление не интерполирует пропуски и не смешивает разные показатели.
"""
from __future__ import annotations

from collections.abc import Iterable

# (номер цикла, год минимума, месяц минимума), WDC-SILSO V2.0.
SOLAR_CYCLE_MINIMA = (
    (22, 1986, 9),
    (23, 1996, 8),
    (24, 2008, 12),
    (25, 2019, 12),
)


def _month_ordinal(year: int, month: int) -> int:
    if not 1 <= month <= 12:
        raise ValueError("Месяц должен быть в диапазоне 1–12")
    return year * 12 + month - 1


def align_cycle_months(
    records: Iterable[dict],
    *,
    metric: str,
    months_after_minimum: int = 60,
) -> list[dict]:
    """Возвращает одинаковые месячные фазы циклов, сохраняя пустые интервалы."""
    if months_after_minimum < 1 or months_after_minimum > 180:
        raise ValueError("Горизонт сравнения должен быть от 1 до 180 месяцев")
    by_month: dict[str, dict] = {}
    for record in records:
        if record.get("metric") != metric:
            continue
        month = str(record.get("month", ""))
        try:
            year_text, month_text = month.split("-", 1)
            _month_ordinal(int(year_text), int(month_text))
            value = float(record["average"])
            count = int(record["count"])
        except (ValueError, TypeError, KeyError):
            continue
        if count <= 0:
            continue
        by_month[month] = {**record, "average": value, "count": count}

    rows = []
    for cycle, start_year, start_month in SOLAR_CYCLE_MINIMA:
        start = _month_ordinal(start_year, start_month)
        for elapsed in range(months_after_minimum):
            absolute = start + elapsed
            year, month0 = divmod(absolute, 12)
            month_key = f"{year:04d}-{month0 + 1:02d}"
            item = by_month.get(month_key)
            rows.append({
                "cycle": cycle,
                "elapsed_month": elapsed,
                "calendar_month": month_key,
                "value": item["average"] if item else None,
                "count": item["count"] if item else 0,
                "source": item.get("source") if item else None,
            })
    return rows
