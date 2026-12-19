from datetime import datetime, timezone

import pytest

from solar_wind.models.observation import DataKind, Observation


def test_observation_keeps_provenance_and_kind():
    now = datetime.now(timezone.utc)
    item = Observation("solar_wind_speed", 420.0, "km/s", now, now, "NOAA SWPC")
    assert item.value == 420.0
    assert item.kind is DataKind.OBSERVATION
    assert item.source == "NOAA SWPC"


def test_observation_rejects_naive_timestamps():
    now = datetime.now()
    with pytest.raises(ValueError, match="часовой пояс"):
        Observation("kp", 3.0, "", now, now, "NOAA")
