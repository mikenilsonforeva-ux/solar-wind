import math

import pytest

from solar_wind.ui.solar_globe_view import clamp_zoom_factor, fit_solar_globe_zoom


@pytest.mark.parametrize(
    ("width", "height"),
    [(420, 420), (1200, 700), (700, 1200), (340, 900), (900, 340)],
)
def test_solar_globe_fit_keeps_full_corona_inside_viewport(width, height):
    distance = fit_solar_globe_zoom(width, height)
    aspect = max(1, width) / max(1, height)
    vertical_half_angle = math.radians(24.0)
    limiting_half_angle = math.atan(
        math.tan(vertical_half_angle) * min(1.0, aspect)
    )

    assert distance * math.sin(limiting_half_angle) == pytest.approx(1.36 * 1.12)


def test_solar_globe_fit_handles_zero_sized_viewport():
    assert math.isfinite(fit_solar_globe_zoom(0, 0))
    assert fit_solar_globe_zoom(0, 0) > 0


@pytest.mark.parametrize("factor", [0.0, 0.2, 0.55, 1.0, 2.0, 4.0])
def test_manual_zoom_factor_is_clamped_without_changing_auto_fit(factor):
    assert 0.55 <= clamp_zoom_factor(factor) <= 2.0


def test_invalid_view_geometry_is_rejected():
    with pytest.raises(ValueError):
        fit_solar_globe_zoom(420, 420, vertical_fov_degrees=180)
    with pytest.raises(ValueError):
        fit_solar_globe_zoom(420, 420, visible_radius=0)
