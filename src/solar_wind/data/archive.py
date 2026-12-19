"""Чтение переносимых архивов наблюдений CSV и JSON."""

from __future__ import annotations

import csv
import json
import math
from datetime import datetime, timezone
from pathlib import Path

from solar_wind.models.observation import DataKind, Observation

ARCHIVE_FORMAT = "solar-wind-observations"
ARCHIVE_VERSION = 1
MAX_ARCHIVE_BYTES = 100 * 1024 * 1024


def _timestamp(value: object, *, fallback: datetime | None = None) -> datetime:
    if value in (None, ""):
        if fallback is not None:
            return fallback
        raise ValueError("Отсутствует временная метка")
    result = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    if result.tzinfo is None:
        result = result.replace(tzinfo=timezone.utc)
    return result.astimezone(timezone.utc)


def _observation(row: dict, received_default: datetime) -> Observation:
    metric = str(row.get("metric") or "").strip()
    source = str(row.get("source") or "").strip()
    if not metric or not source:
        raise ValueError("Не указаны показатель или источник")
    raw_value = row.get("value")
    value = None if raw_value in (None, "") else float(raw_value)
    if value is not None and not math.isfinite(value):
        raise ValueError("Значение должно быть конечным числом")
    kind = DataKind(str(row.get("kind") or DataKind.OBSERVATION.value))
    return Observation(
        metric=metric,
        value=value,
        unit=str(row.get("unit") or ""),
        observed_at=_timestamp(row.get("observed_at")),
        received_at=_timestamp(row.get("received_at"), fallback=received_default),
        source=source,
        kind=kind,
        quality=str(row["quality"]) if row.get("quality") not in (None, "") else None,
    )


def load_archive(path: Path) -> tuple[list[Observation], int]:
    """Загружает CSV или JSON; некорректные строки считает пропущенными."""
    path = Path(path)
    if path.stat().st_size > MAX_ARCHIVE_BYTES:
        raise ValueError("Размер архива превышает допустимые 100 МБ")
    now = datetime.now(timezone.utc)
    if path.suffix.lower() == ".csv":
        with path.open("r", encoding="utf-8-sig", newline="") as stream:
            rows = list(csv.DictReader(stream))
    elif path.suffix.lower() == ".json":
        with path.open("r", encoding="utf-8") as stream:
            document = json.load(stream)
        if not isinstance(document, dict) or document.get("format") != ARCHIVE_FORMAT:
            raise ValueError("Неизвестный формат JSON-архива Solar Wind")
        if document.get("version") != ARCHIVE_VERSION:
            raise ValueError(f"Неподдерживаемая версия архива: {document.get('version')}")
        rows = document.get("observations")
        if not isinstance(rows, list):
            raise ValueError("В JSON-архиве отсутствует список observations")
    else:
        raise ValueError("Поддерживаются архивы CSV и JSON")
    if not rows:
        raise ValueError("Архив не содержит записей")
    accepted: list[Observation] = []
    skipped = 0
    for row in rows:
        try:
            if not isinstance(row, dict):
                raise ValueError("Строка архива должна быть объектом")
            accepted.append(_observation(row, now))
        except (TypeError, ValueError, OverflowError):
            skipped += 1
    if not accepted:
        raise ValueError(f"В архиве нет корректных записей (пропущено: {skipped})")
    return accepted, skipped


def write_json_archive(path: Path, rows: list[dict]) -> None:
    """Сохраняет переносимый архив с версией формата и происхождением данных."""
    document = {
        "format": ARCHIVE_FORMAT,
        "version": ARCHIVE_VERSION,
        "created_at": datetime.now(timezone.utc).isoformat(),
        "observations": rows,
    }
    Path(path).write_text(
        json.dumps(document, ensure_ascii=False, indent=2, allow_nan=False) + "\n",
        encoding="utf-8",
    )
