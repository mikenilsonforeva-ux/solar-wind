"""Общие типы наблюдений, независимые от конкретного источника."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum


class DataKind(StrEnum):
    OBSERVATION = "observation"
    FORECAST = "forecast"
    DERIVED = "derived"


@dataclass(frozen=True, slots=True)
class Observation:
    """Одно измерение или прогноз с происхождением и временными метками."""

    metric: str
    value: float | None
    unit: str
    observed_at: datetime
    received_at: datetime
    source: str
    kind: DataKind = DataKind.OBSERVATION
    quality: str | None = None

    def __post_init__(self) -> None:
        if not self.metric.strip():
            raise ValueError("Имя показателя не может быть пустым")
        if not self.source.strip():
            raise ValueError("Источник данных не может быть пустым")
        if self.observed_at.tzinfo is None or self.received_at.tzinfo is None:
            raise ValueError("Временные метки должны содержать часовой пояс")
