import pytest

from solar_wind.analysis.aia_features import FeatureCandidate
from solar_wind.analysis.solar_geometry import SolarDiskGeometry
from tools.compare_aia304_resolutions import (
    _candidate_records,
    image_difference_stats,
)


def test_image_difference_stats_reports_exact_metrics():
    stats = image_difference_stats(bytes([0, 10, 20, 30]), bytes([0, 12, 16, 40]))

    assert stats["mae"] == 4.0
    assert stats["rmse"] == pytest.approx((0 + 4 + 16 + 100) ** 0.5 / 2)
    assert stats["p95_absolute_difference"] == 10
    assert stats["max_absolute_difference"] == 10
    assert stats["identical_pixel_fraction"] == 0.25


def test_image_difference_stats_rejects_empty_or_different_sizes():
    with pytest.raises(ValueError):
        image_difference_stats(b"", b"")
    with pytest.raises(ValueError):
        image_difference_stats(b"abc", b"ab")



def test_candidate_records_include_disk_normalized_geometry():
    geometry = SolarDiskGeometry(
        center_x=50.0, center_y=60.0, radius=100.0, source="test"
    )
    candidate = FeatureCandidate(
        kind="prominence_candidate",
        x=59, y=69, width=3, height=5, pixels=9, confidence=0.4,
    )

    record = _candidate_records([candidate], geometry)[0]

    assert record["center_x"] == 60.0
    assert record["center_y"] == 71.0
    assert record["center_dx_rsun"] == 0.1
    assert record["center_dy_rsun"] == 0.11
    assert record["bbox_width_rsun"] == 0.03
    assert record["bbox_height_rsun"] == 0.05
    assert record["area_fraction_of_disk"] == pytest.approx(9 / (3.141592653589793 * 10000))
