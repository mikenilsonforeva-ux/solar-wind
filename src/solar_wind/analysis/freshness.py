"""Проверка возраста оперативных данных без подмены исходных измерений."""

from __future__ import annotations

from datetime import datetime, timezone


def age_seconds(observed_at: str | None, *, now: datetime | None = None) -> float | None:
    """Возвращает возраст временной метки в секундах; некорректное время — None."""
    if not isinstance(observed_at, str) or not observed_at.strip():
        return None
    try:
        stamp = datetime.fromisoformat(observed_at.strip().replace("Z", "+00:00"))
    except ValueError:
        return None
    if stamp.tzinfo is None:
        return None
    reference = now or datetime.now(timezone.utc)
    if reference.tzinfo is None:
        raise ValueError("Текущее время должно содержать часовой пояс")
    age = (reference.astimezone(timezone.utc) - stamp.astimezone(timezone.utc)).total_seconds()
    return age if age >= 0 else None


def is_stale(
    observed_at: str | None,
    *,
    stale_after_seconds: float,
    now: datetime | None = None,
) -> bool | None:
    """True — данные старше порога, False — свежие, None — возраст неизвестен."""
    if stale_after_seconds < 0:
        raise ValueError("Порог устаревания не может быть отрицательным")
    age = age_seconds(observed_at, now=now)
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
