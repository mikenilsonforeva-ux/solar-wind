from datetime import datetime, timedelta, timezone

import pytest

from solar_wind.analysis.solar_rotation import (
    DifferentialRotationLaw,
    advance_heliographic_longitude,
    differential_rotation_rate,
)


LAW = DifferentialRotationLaw(
    a_deg_per_day=14.0,
    b_deg_per_day=-2.0,
    c_deg_per_day=-1.0,
    name="synthetic test law",
)


def test_differential_rotation_rate_is_equatorial_at_zero_latitude():
    assert differential_rotation_rate(0.0, LAW) == pytest.approx(14.0)


def test_differential_rotation_rate_decreases_toward_poles_for_test_law():
    assert differential_rotation_rate(60.0, LAW) < differential_rotation_rate(0.0, LAW)
    assert differential_rotation_rate(90.0, LAW) == pytest.approx(11.0)


def test_longitude_advances_by_sidereal_rate_and_wraps():
    start = datetime(2026, 12, 18, tzinfo=timezone.utc)
    end = start + timedelta(days=2)
    result = advance_heliographic_longitude(350.0, 0.0, start, end, LAW)
    assert result == pytest.approx(18.0)


def test_timezone_offsets_represent_the_same_instant():
    start = datetime(2026, 12, 18, 12, tzinfo=timezone(timedelta(hours=3)))
    end = datetime(2026, 12, 18, 9, tzinfo=timezone.utc)
    assert advance_heliographic_longitude(25.0, 10.0, start, end, LAW) == pytest.approx(25.0)


@pytest.mark.parametrize("latitude", [-90.01, 90.01, float("nan")])
def test_rejects_invalid_latitude(latitude):
    with pytest.raises(ValueError, match="широта"):
        differential_rotation_rate(latitude, LAW)


def test_rejects_naive_datetimes():
    with pytest.raises(ValueError, match="часовой пояс"):
        advance_heliographic_longitude(
            0.0,
            0.0,
            datetime(2026, 12, 18),
            datetime(2026, 12, 19, tzinfo=timezone.utc),
            LAW,
        )


def test_rejects_non_finite_rotation_coefficients():
    with pytest.raises(ValueError, match="конечными"):
        DifferentialRotationLaw(float("nan"), 0.0, 0.0, "invalid")
