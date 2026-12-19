"""Локальное хранилище SQLite."""

from __future__ import annotations

import json
import sqlite3
from collections.abc import Iterable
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
                CREATE TABLE IF NOT EXISTS schema_version (
                    version INTEGER NOT NULL
                );
                INSERT INTO schema_version(version)
                    SELECT 1 WHERE NOT EXISTS (SELECT 1 FROM schema_version);
                """
            )

    def save_observation(self, item: Observation) -> None:
        self.save_observations([item])

    def save_observations(self, items: Iterable[Observation]) -> int:
        """Сохраняет пачку наблюдений одной транзакцией (upsert); возвращает их число."""
        rows = [
            (
                item.metric, item.value, item.unit,
                item.observed_at.astimezone(timezone.utc).isoformat(),
                item.received_at.astimezone(timezone.utc).isoformat(),
                item.source, item.kind.value, item.quality,
            )
            for item in items
        ]
        if not rows:
            return 0
        connection = self.connect()
        try:
            with connection:
                connection.executemany(
                    """
                INSERT INTO observations
                    (metric, value, unit, observed_at, received_at, source, kind, quality)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(metric, observed_at, source, kind) DO UPDATE SET
                    value=excluded.value, unit=excluded.unit,
                    received_at=excluded.received_at, quality=excluded.quality
                """,
                    rows,
                )
        finally:
            connection.close()
        return len(rows)

    def load_series(self, metric: str, since: str | None = None,
                    limit: int = 10_000) -> list[tuple[str, float]]:
        """Возвращает (observed_at, value) по возрастанию времени; пропуски не включаются."""
        query = "SELECT observed_at, value FROM observations WHERE metric = ? AND value IS NOT NULL"
        args: list[object] = [metric]
        if since:
            query += " AND observed_at >= ?"
            args.append(since)
        query += " ORDER BY observed_at DESC LIMIT ?"
        args.append(limit)
        connection = self.connect()
        try:
            rows = connection.execute(query, args).fetchall()
        finally:
            connection.close()
        return [(row["observed_at"], row["value"]) for row in reversed(rows)]

    def save_payload(self, provider: str, received_at: str, endpoint: str, payload: object) -> None:
        with self.connect() as connection:
            connection.execute(
                """INSERT INTO provider_payloads(provider, received_at, endpoint, payload_json)
                   VALUES (?, ?, ?, ?)""",
                (provider, received_at, endpoint, json.dumps(payload, ensure_ascii=False)),
            )
