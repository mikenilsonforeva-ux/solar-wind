"""Локальное хранилище SQLite."""

from __future__ import annotations

import json
import math
import sqlite3
from datetime import timezone
from pathlib import Path

from solar_wind.models.observation import Observation


class Database:
    def __init__(self, path: Path) -> None:
        self.path = Path(path)

    def connect(self) -> sqlite3.Connection:
        connection = sqlite3.connect(self.path)
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys = ON")
        return connection

    def initialize(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.connect() as connection:
            connection.executescript(
                """
                CREATE TABLE IF NOT EXISTS observations (
                    id INTEGER PRIMARY KEY,
                    metric TEXT NOT NULL,
                    value REAL,
                    unit TEXT NOT NULL,
                    observed_at TEXT NOT NULL,
                    received_at TEXT NOT NULL,
                    source TEXT NOT NULL,
                    kind TEXT NOT NULL,
                    quality TEXT,
                    UNIQUE(metric, observed_at, source, kind)
                );
                CREATE INDEX IF NOT EXISTS idx_observations_metric_time
                    ON observations(metric, observed_at);
                CREATE TABLE IF NOT EXISTS provider_payloads (
                    id INTEGER PRIMARY KEY,
                    provider TEXT NOT NULL,
                    received_at TEXT NOT NULL,
                    endpoint TEXT NOT NULL,
                    payload_json TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS idx_payloads_provider_time
                    ON provider_payloads(provider, received_at);
                CREATE TABLE IF NOT EXISTS historical_monthly_indices (
                    month TEXT NOT NULL,
                    metric TEXT NOT NULL,
                    source TEXT NOT NULL,
                    count INTEGER NOT NULL,
                    minimum REAL NOT NULL,
                    average REAL NOT NULL,
                    maximum REAL NOT NULL,
                    metadata_json TEXT NOT NULL DEFAULT '{}',
                    retrieved_at TEXT NOT NULL,
                    PRIMARY KEY(month, metric, source)
                );
                CREATE INDEX IF NOT EXISTS idx_historical_indices_metric_month
                    ON historical_monthly_indices(metric, month);
                CREATE TABLE IF NOT EXISTS historical_import_state (
                    month TEXT NOT NULL,
                    metric TEXT NOT NULL,
                    status TEXT NOT NULL,
                    last_attempt_at TEXT NOT NULL,
                    successful_at TEXT,
                    last_error TEXT,
                    PRIMARY KEY(month, metric)
                );
                CREATE INDEX IF NOT EXISTS idx_historical_import_status
                    ON historical_import_state(status, month);
                CREATE TABLE IF NOT EXISTS solar_region_history (
                    observed_date TEXT NOT NULL,
                    region INTEGER NOT NULL,
                    retrieved_at TEXT NOT NULL,
                    source TEXT NOT NULL,
                    payload_json TEXT NOT NULL,
                    PRIMARY KEY(observed_date, region)
                );
                CREATE INDEX IF NOT EXISTS idx_solar_region_history_region_date
                    ON solar_region_history(region, observed_date);
                CREATE TABLE IF NOT EXISTS schema_version (
                    version INTEGER NOT NULL
                );
                INSERT INTO schema_version(version)
                    SELECT 1 WHERE NOT EXISTS (SELECT 1 FROM schema_version);
                """
            )

    def save_observation(self, item: Observation) -> None:
        observed = item.observed_at.astimezone(timezone.utc).isoformat()
        received = item.received_at.astimezone(timezone.utc).isoformat()
        with self.connect() as connection:
            connection.execute(
                """
                INSERT INTO observations
                    (metric, value, unit, observed_at, received_at, source, kind, quality)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(metric, observed_at, source, kind) DO UPDATE SET
                    value=excluded.value, unit=excluded.unit,
                    received_at=excluded.received_at, quality=excluded.quality
                """,
                (
                    item.metric, item.value, item.unit, observed, received,
                    item.source, item.kind.value, item.quality,
                ),
            )

    def save_observations(self, items: list[Observation]) -> None:
        """Пакетно добавляет новые точки ряда, не переписывая уже сохранённые."""
        records = [
            (
                item.metric, item.value, item.unit,
                item.observed_at.astimezone(timezone.utc).isoformat(),
                item.received_at.astimezone(timezone.utc).isoformat(),
                item.source, item.kind.value, item.quality,
            )
            for item in items
        ]
        if not records:
            return
        with self.connect() as connection:
            connection.executemany(
                """
                INSERT INTO observations
                    (metric, value, unit, observed_at, received_at, source, kind, quality)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(metric, observed_at, source, kind) DO NOTHING
                """,
                records,
            )

    def replace_forecast_observations(self, items: list[Observation]) -> None:
        """Заменяет текущий выпуск прогноза, не смешивая его с измерениями."""
        records = [
            (
                item.metric, item.value, item.unit,
                item.observed_at.astimezone(timezone.utc).isoformat(),
                item.received_at.astimezone(timezone.utc).isoformat(),
                item.source, item.kind.value, item.quality,
            )
            for item in items
        ]
        with self.connect() as connection:
            connection.execute(
                "DELETE FROM observations WHERE metric = ? AND kind = ?",
                ("kp_forecast", "forecast"),
            )
            if records:
                connection.executemany(
                    """INSERT INTO observations
                    (metric, value, unit, observed_at, received_at, source, kind, quality)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
                    records,
                )

    def import_observations(self, items: list[Observation]) -> int:
        """Импортирует архивные записи, пропуская дубликаты; возвращает число новых строк."""
        records = [
            (
                item.metric, item.value, item.unit,
                item.observed_at.astimezone(timezone.utc).isoformat(),
                item.received_at.astimezone(timezone.utc).isoformat(),
                item.source, item.kind.value, item.quality,
            )
            for item in items
        ]
        if not records:
            return 0
        with self.connect() as connection:
            before = connection.total_changes
            connection.executemany(
                """
                INSERT INTO observations
                    (metric, value, unit, observed_at, received_at, source, kind, quality)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(metric, observed_at, source, kind) DO NOTHING
                """,
                records,
            )
            return connection.total_changes - before

    def load_series(self, metric: str, since: str | None = None,
                    limit: int = 10_000) -> list[tuple[str, float]]:
        """Возвращает временной ряд в хронологическом порядке без пустых значений."""
        rows = self.list_observations(metric=metric, since=since, limit=limit)
        return [(row["observed_at"], row["value"]) for row in rows if row["value"] is not None]

    def list_observations(
        self, *, metric: str | None = None, since: str | None = None,
        limit: int = 10000,
    ) -> list[dict]:
        """Возвращает наблюдения для архива и аналитики в хронологическом порядке."""
        clauses = []
        parameters: list[object] = []
        if metric:
            clauses.append("metric = ?")
            parameters.append(metric)
        if since:
            clauses.append("observed_at >= ?")
            parameters.append(since)
        where = " WHERE " + " AND ".join(clauses) if clauses else ""
        parameters.append(max(1, min(int(limit), 100000)))
        with self.connect() as connection:
            rows = connection.execute(
                "SELECT metric, value, unit, observed_at, received_at, source, kind, quality "
                "FROM observations" + where +
                " ORDER BY observed_at ASC LIMIT ?",
                parameters,
            ).fetchall()
        return [dict(row) for row in rows]

    def monthly_statistics(
        self, metric: str, *, since: str | None = None, limit: int = 240,
    ) -> list[dict]:
        """Агрегирует только фактические наблюдения по календарным месяцам UTC."""
        clauses = ["metric = ?", "kind = 'observation'", "value IS NOT NULL"]
        parameters: list[object] = [metric]
        if since:
            clauses.append("observed_at >= ?")
            parameters.append(since)
        parameters.append(max(1, min(int(limit), 1200)))
        with self.connect() as connection:
            rows = connection.execute(
                "SELECT substr(observed_at, 1, 7) AS month, COUNT(*) AS count, "
                "MIN(value) AS minimum, AVG(value) AS average, MAX(value) AS maximum "
                "FROM observations WHERE " + " AND ".join(clauses) +
                " GROUP BY substr(observed_at, 1, 7) ORDER BY month ASC LIMIT ?",
                parameters,
            ).fetchall()
        return [dict(row) for row in rows]


    def save_historical_month_result(
        self, *, month: str, metric: str, source: str, summary: dict | None,
        status: str, attempted_at: str, error: str | None = None,
    ) -> None:
        """Сохраняет месячную сводку и состояние импорта независимо по каждому индексу.

        Ошибка или пустой ответ не стирают ранее успешно сохранённую сводку.
        """
        if status not in {"imported", "empty", "error"}:
            raise ValueError("Недопустимый статус исторического импорта")
        with self.connect() as connection:
            if summary is not None:
                count = int(summary["count"])
                minimum = float(summary["minimum"])
                average = float(summary["average"])
                maximum = float(summary["maximum"])
                if count <= 0 or not all(
                    math.isfinite(value)
                    for value in (minimum, average, maximum)
                ):
                    raise ValueError("Некорректная месячная сводка")
                metadata = {
                    key: value for key, value in summary.items()
                    if key not in {"count", "minimum", "average", "maximum"}
                }
                connection.execute(
                    """
                    INSERT INTO historical_monthly_indices
                        (month, metric, source, count, minimum, average, maximum,
                         metadata_json, retrieved_at)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                    ON CONFLICT(month, metric, source) DO UPDATE SET
                        count=excluded.count, minimum=excluded.minimum,
                        average=excluded.average, maximum=excluded.maximum,
                        metadata_json=excluded.metadata_json,
                        retrieved_at=excluded.retrieved_at
                    """,
                    (month, metric, source, count, minimum, average, maximum,
                     json.dumps(metadata, ensure_ascii=False), attempted_at),
                )
            connection.execute(
                """
                INSERT INTO historical_import_state
                    (month, metric, status, last_attempt_at, successful_at, last_error)
                VALUES (?, ?, ?, ?, ?, ?)
                ON CONFLICT(month, metric) DO UPDATE SET
                    status=excluded.status,
                    last_attempt_at=excluded.last_attempt_at,
                    successful_at=COALESCE(excluded.successful_at,
                                           historical_import_state.successful_at),
                    last_error=excluded.last_error
                """,
                (month, metric, status, attempted_at,
                 attempted_at if summary is not None else None, error),
            )

    def list_historical_months(
        self, metric: str | None = None, *, limit: int = 1200,
    ) -> list[dict]:
        """Возвращает только реально сохранённые месячные сводки."""
        parameters: list[object] = []
        where = ""
        if metric:
            where = " WHERE metric = ?"
            parameters.append(metric)
        parameters.append(max(1, min(int(limit), 1200)))
        with self.connect() as connection:
            rows = connection.execute(
                "SELECT month, metric, source, count, minimum, average, maximum, "
                "metadata_json, retrieved_at FROM historical_monthly_indices"
                + where + " ORDER BY month ASC, metric ASC LIMIT ?",
                parameters,
            ).fetchall()
        result = []
        for row in rows:
            item = dict(row)
            item["metadata"] = json.loads(item.pop("metadata_json"))
            result.append(item)
        return result

    def list_historical_import_state(
        self, *, status: str | None = None, limit: int = 1200,
    ) -> list[dict]:
        """Возвращает журнал попыток; ошибки и пустые месяцы можно повторить."""
        parameters: list[object] = []
        where = ""
        if status:
            where = " WHERE status = ?"
            parameters.append(status)
        parameters.append(max(1, min(int(limit), 1200)))
        with self.connect() as connection:
            rows = connection.execute(
                "SELECT month, metric, status, last_attempt_at, successful_at, last_error "
                "FROM historical_import_state" + where
                + " ORDER BY month ASC, metric ASC LIMIT ?",
                parameters,
            ).fetchall()
        return [dict(row) for row in rows]


    def save_solar_region_history(
        self, regions: list[dict], *, retrieved_at: str,
        source: str = "NOAA SWPC Solar Region Summary",
    ) -> int:
        """Сохраняет только реально опубликованные дневные записи SRS."""
        if not regions:
            return 0
        normalized = []
        seen = set()
        for item in regions:
            if not isinstance(item, dict):
                raise ValueError("Некорректная запись активной области")
            observed_date = item.get("observed_date")
            region = item.get("region")
            if not isinstance(observed_date, str):
                raise ValueError("В SRS отсутствует дата наблюдения")
            from datetime import date
            try:
                date.fromisoformat(observed_date)
            except ValueError as exc:
                raise ValueError("Некорректная дата наблюдения SRS") from exc
            if type(region) is not int or not 0 <= region <= 9999:
                raise ValueError("Некорректный номер NOAA-региона")
            key = (observed_date, region)
            if key in seen:
                raise ValueError("Повтор NOAA-региона в одном SRS")
            seen.add(key)
            normalized.append((observed_date, region, retrieved_at, source,
                               json.dumps(item, ensure_ascii=False, allow_nan=False)))
        with self.connect() as connection:
            connection.executemany(
                """
                INSERT INTO solar_region_history
                    (observed_date, region, retrieved_at, source, payload_json)
                VALUES (?, ?, ?, ?, ?)
                ON CONFLICT(observed_date, region) DO UPDATE SET
                    retrieved_at=excluded.retrieved_at,
                    source=excluded.source,
                    payload_json=excluded.payload_json
                """,
                normalized,
            )
        return len(normalized)

    def list_solar_region_history(
        self, *, region: int | None = None, start_date: str | None = None,
        end_date: str | None = None, limit: int = 5000,
    ) -> list[dict]:
        """Возвращает дневные записи SRS; отсутствие строки не означает исчезновение."""
        clauses = []
        parameters: list[object] = []
        if region is not None:
            clauses.append("region = ?")
            parameters.append(region)
        if start_date:
            clauses.append("observed_date >= ?")
            parameters.append(start_date)
        if end_date:
            clauses.append("observed_date <= ?")
            parameters.append(end_date)
        where = " WHERE " + " AND ".join(clauses) if clauses else ""
        parameters.append(max(1, min(int(limit), 20000)))
        with self.connect() as connection:
            rows = connection.execute(
                "SELECT observed_date, region, retrieved_at, source, payload_json "
                "FROM solar_region_history" + where
                + " ORDER BY observed_date DESC, region ASC LIMIT ?",
                parameters,
            ).fetchall()
        result = []
        for row in rows:
            item = dict(row)
            payload = json.loads(item.pop("payload_json"))
            item.update(payload)
            result.append(item)
        return result

    def save_payload(self, provider: str, received_at: str, endpoint: str, payload: object) -> None:
        with self.connect() as connection:
            connection.execute(
                """INSERT INTO provider_payloads(provider, received_at, endpoint, payload_json)
                   VALUES (?, ?, ?, ?)""",
                (provider, received_at, endpoint, json.dumps(payload, ensure_ascii=False)),
            )
