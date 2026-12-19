"""Pure viewport calculations for the interactive solar globe."""

from __future__ import annotations

import math


def fit_solar_globe_zoom(
    width: int,
    height: int,
    *,
    vertical_fov_degrees: float = 48.0,
    visible_radius: float = 1.36,
    margin: float = 1.12,
) -> float:
    """Calculate camera distance that keeps the complete globe and corona visible.

    The limiting half-angle follows the narrower viewport dimension. Treating
    the artwork as a bounding sphere makes the fit safe at every rotation.
    """
    if not 0.0 < vertical_fov_degrees < 180.0:
        raise ValueError("Поле зрения должно быть между 0 и 180 градусами.")
    if not math.isfinite(visible_radius) or visible_radius <= 0:
        raise ValueError("Радиус видимой области должен быть положительным.")
    if not math.isfinite(margin) or margin < 1.0:
        raise ValueError("Коэффициент отступа должен быть не меньше 1.")

    aspect = max(1, width) / max(1, height)
    vertical_half_angle = math.radians(vertical_fov_degrees / 2.0)
    limiting_half_angle = math.atan(
        math.tan(vertical_half_angle) * min(1.0, aspect)
    )
    return visible_radius * margin / math.sin(limiting_half_angle)


def clamp_zoom_factor(factor: float, *, minimum: float = 0.55, maximum: float = 2.0) -> float:
    """Bound user zoom relative to the automatically fitted camera distance."""
    return max(minimum, min(maximum, factor))
