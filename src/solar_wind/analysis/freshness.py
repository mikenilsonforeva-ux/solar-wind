"""Проверка возраста оперативных данных без подмены исходных измерений."""

from __future__ import annotations

from datetime import UTC, datetime

# Пороги устаревания по умолчанию: оперативные потоки NOAA обновляются раз в минуты,
# Kp — раз в 3 часа, суточные индексы — раз в сутки (порог с запасом на задержку источника).
LIVE_STREAM_STALE_AFTER_SECONDS = 900
KP_STALE_AFTER_SECONDS = 14_400
DAILY_INDEX_STALE_AFTER_SECONDS = 259_200
# OVATION обновляется каждые несколько минут; наблюдение старше часа — устаревшая модель.
OVATION_STALE_AFTER_SECONDS = 3600


def age_seconds(
    observed_at: str | None, *, now: datetime | None = None, assume_utc: bool = False
) -> float | None:
    """Возвращает возраст временной метки в секундах; некорректное время — None.

    Метка без часового пояса считается неизвестной, если не передан ``assume_utc=True``
    (для источников вроде NOAA SWPC, которые документируют время как UTC без указания пояса).
    """
    if not isinstance(observed_at, str) or not observed_at.strip():
        return None
    try:
        stamp = datetime.fromisoformat(observed_at.strip().replace("Z", "+00:00"))
    except ValueError:
        return None
    if stamp.tzinfo is None:
        if not assume_utc:
            return None
        stamp = stamp.replace(tzinfo=UTC)
    reference = now or datetime.now(UTC)
    if reference.tzinfo is None:
        raise ValueError("Текущее время должно содержать часовой пояс")
    age = (reference.astimezone(UTC) - stamp.astimezone(UTC)).total_seconds()
    return age if age >= 0 else None


def is_stale(
    observed_at: str | None,
    *,
    stale_after_seconds: float,
    now: datetime | None = None,
    assume_utc: bool = False,
) -> bool | None:
    """True — данные старше порога, False — свежие, None — возраст неизвестен."""
    if stale_after_seconds < 0:
        raise ValueError("Порог устаревания не может быть отрицательным")
    age = age_seconds(observed_at, now=now, assume_utc=assume_utc)
    return None if age is None else age > stale_after_seconds


def format_age(seconds: float | None) -> str:
    """Краткая русская подпись возраста."""
    if seconds is None:
        return "возраст неизвестен"
    minutes = int(seconds // 60)
    if minutes < 1:
        return "менее минуты"
    if minutes < 60:
        return f"{minutes} мин"
    hours, remainder = divmod(minutes, 60)
    if hours < 24:
        return f"{hours} ч {remainder} мин" if remainder else f"{hours} ч"
    days, remainder_hours = divmod(hours, 24)
    return f"{days} дн {remainder_hours} ч" if remainder_hours else f"{days} дн"


def describe_age(
    observed_at: str | None,
    stale_after_seconds: float,
    *,
    now: datetime | None = None,
    assume_utc: bool = False,
) -> str:
    """Подпись возраста для UI: «5 мин», «УСТАРЕЛО · 3 ч» или «возраст неизвестен»."""
    age = age_seconds(observed_at, now=now, assume_utc=assume_utc)
    if age is None:
        return format_age(None)
    if age > stale_after_seconds:
        return f"УСТАРЕЛО · {format_age(age)}"
    return format_age(age)


def format_utc(value: str | None) -> str:
    """Читаемое время для UI: «2026-12-19 10:01 UTC»; метка без пояса считается UTC."""
    if not isinstance(value, str) or not value.strip():
        return "—"
    try:
        stamp = datetime.fromisoformat(value.strip().replace("Z", "+00:00"))
    except ValueError:
        return value
    if stamp.tzinfo is None:
        stamp = stamp.replace(tzinfo=UTC)
    return stamp.astimezone(UTC).strftime("%Y-%m-%d %H:%M UTC")
