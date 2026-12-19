"""Локальное хранилище SQLite."""

from __future__ import annotations

import json
import sqlite3
from calendar import monthrange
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
                    sample_count INTEGER NOT NULL DEFAULT 0,
                    minimum REAL,
                    average REAL,
                    maximum REAL,
                    status_counts_json TEXT NOT NULL DEFAULT '{}',
                    fetched_at TEXT NOT NULL,
                    state TEXT NOT NULL CHECK(state IN ('available', 'empty', 'error')),
                    error TEXT,
                    expected_samples INTEGER NOT NULL DEFAULT 0,
                    PRIMARY KEY(month, metric, source)
                );
                CREATE INDEX IF NOT EXISTS idx_historical_indices_metric_month
                    ON historical_monthly_indices(metric, month);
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

    def save_payload(self, provider: str, received_at: str, endpoint: str, payload: object) -> None:
        with self.connect() as connection:
            connection.execute(
                """INSERT INTO provider_payloads(provider, received_at, endpoint, payload_json)
                   VALUES (?, ?, ?, ?)""",
                (provider, received_at, endpoint, json.dumps(payload, ensure_ascii=False)),
            )


    def save_historical_month(self, result: dict) -> int:
        """Сохраняет независимые результаты источников; ошибка не затирает успешный месяц."""
        month = str(result.get("month", ""))
        if len(month) != 7 or month[4] != "-" or not month[:4].isdigit() or not month[5:].isdigit():
            raise ValueError("Некорректный месяц исторического индекса")
        fetched_at = str(result.get("retrieved_at") or "")
        if not fetched_at:
            raise ValueError("Не указано время получения")
        definitions = (
            ("f107", "GFZ Potsdam Fobs", 0),
            ("ap", "GFZ Potsdam Ap", 0),
            ("symh", "WDC Kyoto SYM-H", 0),
        )
        saved = 0
        with self.connect() as connection:
            year, month_number = (int(part) for part in month.split("-"))
            days_in_month = monthrange(year, month_number)[1]
            for metric, source, _ in definitions:
                expected = days_in_month if metric in ("f107", "ap") else days_in_month * 24 * 60
                error = (result.get("errors") or {}).get(metric)
                summary = result.get(metric)
                if error:
                    state, count = "error", 0
                    minimum = average = maximum = None
                    status_counts = {}
                elif summary is None:
                    state, count = "empty", 0
                    minimum = average = maximum = None
                    status_counts = {}
                else:
                    state = "available"
                    count = max(0, int(summary.get("count", 0)))
                    minimum = summary.get("minimum")
                    average = summary.get("average")
                    maximum = summary.get("maximum")
                    status_counts = summary.get("status_counts") or {}
                    if count == 0 or any(value is None for value in (minimum, average, maximum)):
                        raise ValueError(f"Некорректная сводка {metric} за {month}")
                cursor = connection.execute(
                    """
                    INSERT INTO historical_monthly_indices
                        (month, metric, source, sample_count, minimum, average, maximum,
                         status_counts_json, fetched_at, state, error, expected_samples)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    ON CONFLICT(month, metric, source) DO UPDATE SET
                        sample_count=excluded.sample_count,
                        minimum=excluded.minimum,
                        average=excluded.average,
                        maximum=excluded.maximum,
                        status_counts_json=excluded.status_counts_json,
                        fetched_at=excluded.fetched_at,
                        state=excluded.state,
                        error=excluded.error,
                        expected_samples=excluded.expected_samples
                    WHERE historical_monthly_indices.state = 'error'
                       OR excluded.state != 'error'
                    """,
                    (month, metric, source, count, minimum, average, maximum,
                     json.dumps(status_counts, ensure_ascii=False, sort_keys=True),
                     fetched_at, state, str(error) if error else None, expected),
                )
                saved += max(0, cursor.rowcount)
        return saved

    def list_historical_monthly_indices(
        self, *, metric: str | None = None, start_month: str | None = None,
        end_month: str | None = None, limit: int = 2000,
    ) -> list[dict]:
        clauses = []
        parameters: list[object] = []
        if metric:
            clauses.append("metric = ?")
            parameters.append(metric)
        if start_month:
            clauses.append("month >= ?")
            parameters.append(start_month)
        if end_month:
            clauses.append("month <= ?")
            parameters.append(end_month)
        where = " WHERE " + " AND ".join(clauses) if clauses else ""
        parameters.append(max(1, min(int(limit), 10000)))
        with self.connect() as connection:
            rows = connection.execute(
                "SELECT month, metric, source, sample_count, minimum, average, maximum, "
                "status_counts_json, fetched_at, state, error, expected_samples "
                "FROM historical_monthly_indices" + where +
                " ORDER BY month ASC, metric ASC LIMIT ?",
                parameters,
            ).fetchall()
        output = []
        for row in rows:
            item = dict(row)
            try:
                item["status_counts"] = json.loads(item.pop("status_counts_json"))
            except (TypeError, json.JSONDecodeError):
                item["status_counts"] = {}
            item["coverage_percent"] = (
                min(100.0, item["sample_count"] / item["expected_samples"] * 100.0)
                if item["expected_samples"] else None
            )
            output.append(item)
        return output

    def historical_import_state(self, start_month: str, end_month: str) -> dict:
        """Возвращает завершённые и требующие повтора месяцы по каждому источнику."""
        rows = self.list_historical_monthly_indices(
            start_month=start_month, end_month=end_month, limit=10000,
        )
        state = {}
        for row in rows:
            state[(row["month"], row["metric"])] = row["state"]
        return state
