from datetime import UTC, datetime

import pytest

from solar_wind.data.providers.aurora_conditions import (
    darkness_label,
    parse_cloud_forecast,
    solar_elevation,
)


def test_solar_elevation_is_high_near_equatorial_noon():
    value = solar_elevation(datetime(2026, 3, 20, 12, tzinfo=UTC), 0, 0)
    assert 85 <= value <= 90


def test_solar_elevation_is_below_horizon_at_local_midnight():
    value = solar_elevation(datetime(2026, 12, 21, 0, tzinfo=UTC), 51, 2)
    assert value < -30


@pytest.mark.parametrize(
    ("elevation", "label"),
    [
        (-25, "Астрономическая ночь"),
        (-15, "Астрономические сумерки"),
        (-9, "Навигационные сумерки"),
        (-3, "Гражданские сумерки"),
        (10, "Солнце над горизонтом"),
    ],
)
def test_darkness_classification(elevation, label):
    assert darkness_label(elevation) == label


def test_parse_cloud_forecast_selects_nearest_valid_hour():
    target = datetime(2026, 12, 19, 21, 25, tzinfo=UTC)
    payload = {
        "timezone": "Europe/Paris",
        "hourly": {
            "time": [int(datetime(2026, 12, 19, 21, tzinfo=UTC).timestamp()),
                     int(datetime(2026, 12, 19, 22, tzinfo=UTC).timestamp())],
            "cloud_cover": [37, 88],
        },
    }
    result = parse_cloud_forecast(payload, target)
    assert result["cloud_cover_percent"] == 37
    assert result["time_offset_minutes"] == 25
    assert result["forecast_time"] == "2026-12-19T21:00:00+00:00"


def test_parse_cloud_forecast_rejects_malformed_hourly_data():
    with pytest.raises(ValueError):
        parse_cloud_forecast({"hourly": {"time": [], "cloud_cover": []}},
                             datetime.now(UTC))
