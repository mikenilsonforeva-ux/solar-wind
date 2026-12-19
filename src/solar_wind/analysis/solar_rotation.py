"""Differential-rotation utilities in heliographic coordinates.

These functions operate only after image coordinates have been converted to
heliographic longitude/latitude using a valid observer/WCS solution. They do
not perform that projection and must not be applied directly to image-plane
polar angles.

The coefficients are supplied by the caller so the selected empirical
rotation law remains explicit and traceable. Rates are sidereal degrees/day.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from math import isfinite, radians, sin


@dataclass(frozen=True, slots=True)
class DifferentialRotationLaw:
    """Latitude-dependent sidereal rotation law in degrees/day.

    omega(latitude) = a + b*sin(latitude)^2 + c*sin(latitude)^4
    """

    a_deg_per_day: float
    b_deg_per_day: float
    c_deg_per_day: float
    name: str

    def __post_init__(self) -> None:
        values = (self.a_deg_per_day, self.b_deg_per_day, self.c_deg_per_day)
        if not all(isfinite(value) for value in values):
            raise ValueError("Коэффициенты вращения должны быть конечными числами.")
        if not self.name.strip():
            raise ValueError("Для закона вращения требуется название.")


def differential_rotation_rate(
    latitude_deg: float,
    law: DifferentialRotationLaw,
) -> float:
    """Return sidereal angular rate at heliographic latitude, degrees/day."""
    if not isfinite(latitude_deg) or not -90.0 <= latitude_deg <= 90.0:
        raise ValueError("Гелиографическая широта должна находиться в диапазоне [-90, 90].")
    sine_squared = sin(radians(latitude_deg)) ** 2
    return (
        law.a_deg_per_day
        + law.b_deg_per_day * sine_squared
        + law.c_deg_per_day * sine_squared**2
    )


def advance_heliographic_longitude(
    longitude_deg: float,
    latitude_deg: float,
    start: datetime,
    end: datetime,
    law: DifferentialRotationLaw,
) -> float:
    """Advance a heliographic longitude under a fixed-latitude rotation law.

    Datetimes must be timezone-aware. The returned longitude is normalized to
    [0, 360). This is sidereal surface rotation only: observer orbital motion,
    projection, latitude evolution, and feature evolution are not included.
    """
    if not isfinite(longitude_deg):
        raise ValueError("Гелиографическая долгота должна быть конечным числом.")
    if start.tzinfo is None or start.utcoffset() is None:
        raise ValueError("Начальное время должно содержать часовой пояс.")
    if end.tzinfo is None or end.utcoffset() is None:
        raise ValueError("Конечное время должно содержать часовой пояс.")
    elapsed_days = (
        end.astimezone(timezone.utc) - start.astimezone(timezone.utc)
    ).total_seconds() / 86400.0
    rate = differential_rotation_rate(latitude_deg, law)
    return (longitude_deg + rate * elapsed_days) % 360.0
