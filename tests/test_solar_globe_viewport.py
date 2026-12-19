import math

import pytest

from solar_wind.ui.solar_globe import fit_solar_globe_zoom


@pytest.mark.parametrize(
    ("width", "height"),
    [(420, 420), (1200, 700), (700, 1200), (340, 900), (900, 340)],
)
def test_solar_globe_fit_keeps_corona_inside_viewport(width, height):
    distance = fit_solar_globe_zoom(width, height)
    aspect = max(1, width) / max(1, height)
    half_fov = math.radians(48.0 / 2.0)
    vertical_half_extent = distance * math.tan(half_fov)
    horizontal_half_extent = vertical_half_extent * aspect
    required_extent = 1.36 * 1.12

    assert vertical_half_extent >= required_extent
    assert horizontal_half_extent >= required_extent


def test_solar_globe_fit_handles_zero_sized_viewport():
    assert math.isfinite(fit_solar_globe_zoom(0, 0))
    assert fit_solar_globe_zoom(0, 0) > 0
