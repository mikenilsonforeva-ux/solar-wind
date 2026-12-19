import pytest

from tools.compare_aia304_resolutions import image_difference_stats


def test_image_difference_stats_reports_exact_metrics():
    stats = image_difference_stats(bytes([0, 10, 20, 30]), bytes([0, 12, 16, 40]))

    assert stats["mae"] == 3.0
    assert stats["rmse"] == pytest.approx((0 + 4 + 16 + 100) ** 0.5 / 2)
    assert stats["p95_absolute_difference"] == 10
    assert stats["max_absolute_difference"] == 10
    assert stats["identical_pixel_fraction"] == 0.25


def test_image_difference_stats_rejects_empty_or_different_sizes():
    with pytest.raises(ValueError):
        image_difference_stats(b"", b"")
    with pytest.raises(ValueError):
        image_difference_stats(b"abc", b"ab")
