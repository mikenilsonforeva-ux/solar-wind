from datetime import datetime, timedelta, timezone

from solar_wind.analysis.cme_impact import assess_cme_impacts


def _rows(start, field, values, step_minutes=60):
    return [
        {"time_tag": (start + timedelta(minutes=index * step_minutes)).isoformat(),
         field: value}
        for index, value in enumerate(values)
    ]


def test_future_earth_directed_cme_is_pending_not_assessed():
    now = datetime(2026, 12, 19, 12, tzinfo=timezone.utc)
    result = assess_cme_impacts(
        [{"id": "CME-1", "earth_directed_model": True,
          "forecast_arrival": (now + timedelta(hours=4)).isoformat()}],
        now=now,
    )
    assert result[0]["status"] == "arrival_pending"
    assert result[0]["comparisons"] == {}


def test_non_earth_directed_cme_is_not_compared():
    result = assess_cme_impacts(
        [{"id": "CME-2", "earth_directed_model": False,
          "forecast_arrival": "2026-12-19T10:00:00Z"}],
        now=datetime(2026, 12, 19, 12, tzinfo=timezone.utc),
    )
    assert result[0]["status"] == "not_marked_earth_directed_by_enlil"


def test_reports_pre_post_medians_without_claiming_causation():
    arrival = datetime(2026, 12, 19, 10, tzinfo=timezone.utc)
    now = arrival + timedelta(hours=2)
    start = arrival - timedelta(hours=5)
    wind = _rows(start, "speed", [400, 410, 390, 405, 395, 520, 530, 510, 525, 515])
    mag = _rows(start, "bz", [-2, -3, -1, -2, -2, -12, -14, -11, -13, -12])
    result = assess_cme_impacts(
        [{"id": "CME-3", "earth_directed_model": True,
          "forecast_arrival": arrival.isoformat()}],
        wind_history=wind,
        mag_history=mag,
        now=now,
    )[0]
    assert result["status"] == "comparison_available"
    assert result["comparisons"]["speed_km_s"]["before"] == 400
    assert result["comparisons"]["speed_km_s"]["after"] == 520
    assert result["comparisons"]["bz_gsm_nt"]["delta"] < 0


def test_insufficient_samples_are_not_filled_or_interpolated():
    arrival = datetime(2026, 12, 19, 10, tzinfo=timezone.utc)
    result = assess_cme_impacts(
        [{"id": "CME-4", "earth_directed_model": True,
          "forecast_arrival": arrival.isoformat()}],
        wind_history=_rows(arrival - timedelta(hours=1), "speed", [450, 500]),
        now=arrival + timedelta(hours=1),
    )[0]
    assert result["status"] == "insufficient_history"
    assert result["comparisons"] == {}


def test_old_arrival_outside_recent_history_is_reported():
    now = datetime(2026, 12, 19, 12, tzinfo=timezone.utc)
    result = assess_cme_impacts(
        [{"id": "CME-5", "earth_directed_model": True,
          "forecast_arrival": (now - timedelta(hours=13)).isoformat()}],
        now=now,
    )
    assert result[0]["status"] == "outside_recent_wind_history"
