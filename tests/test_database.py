from datetime import datetime, timezone

from solar_wind.data.database import Database
from solar_wind.models.observation import DataKind, Observation


def test_database_initializes_and_upserts_observations(tmp_path):
    db = Database(tmp_path / "nested" / "solar.sqlite3")
    db.initialize()
    now = datetime.now(timezone.utc)
    item = Observation("kp", 2.0, "", now, now, "NOAA")
    db.save_observation(item)
    db.save_observation(Observation("kp", 3.0, "", now, now, "NOAA"))

    with db.connect() as connection:
        rows = connection.execute("SELECT * FROM observations").fetchall()
    assert len(rows) == 1
    assert rows[0]["value"] == 3.0



def test_database_lists_observations_by_period_and_metric(tmp_path):
    db = Database(tmp_path / "solar.sqlite3")
    db.initialize()
    older = datetime(2026, 12, 18, 10, tzinfo=timezone.utc)
    newer = datetime(2026, 12, 19, 10, tzinfo=timezone.utc)
    db.save_observation(Observation("kp", 3.0, "", older, older, "NOAA"))
    db.save_observation(Observation("kp", 5.0, "", newer, newer, "NOAA"))
    db.save_observation(Observation("bz", -4.0, "nT", newer, newer, "NOAA"))

    rows = db.list_observations(metric="kp", since="2026-12-19T00:00:00+00:00")

    assert len(rows) == 1
    assert rows[0]["metric"] == "kp"
    assert rows[0]["value"] == 5.0



def test_database_bulk_saves_history_without_replacing_existing_rows(tmp_path):
    db = Database(tmp_path / "solar.sqlite3")
    db.initialize()
    now = datetime.now(timezone.utc)
    original = Observation("kp", 2.0, "", now, now, "NOAA")
    db.save_observations([original])
    db.save_observations([Observation("kp", 7.0, "", now, now, "NOAA")])

    rows = db.list_observations(metric="kp")

    assert len(rows) == 1
    assert rows[0]["value"] == 2.0



def test_replace_forecast_observations_replaces_only_forecast_rows(tmp_path):
    db = Database(tmp_path / "solar.sqlite3")
    db.initialize()
    old_time = datetime(2026, 12, 20, 12, tzinfo=timezone.utc)
    new_time = datetime(2026, 12, 21, 12, tzinfo=timezone.utc)
    issued = datetime(2026, 12, 19, 12, tzinfo=timezone.utc)
    db.save_observation(Observation("kp", 3.0, "", old_time, issued, "NOAA"))
    db.replace_forecast_observations([
        Observation("kp_forecast", 5.0, "Kp", old_time, issued, "NOAA forecast",
                    kind=DataKind.FORECAST, quality="predicted")
    ])
    db.replace_forecast_observations([
        Observation("kp_forecast", 4.0, "Kp", new_time, issued, "NOAA forecast",
                    kind=DataKind.FORECAST, quality="predicted")
    ])

    forecasts = db.list_observations(metric="kp_forecast")
    observations = db.list_observations(metric="kp")

    assert len(forecasts) == 1
    assert forecasts[0]["value"] == 4.0
    assert forecasts[0]["kind"] == "forecast"
    assert observations[0]["value"] == 3.0


def test_monthly_statistics_uses_observations_only_and_groups_in_utc(tmp_path):
    db = Database(tmp_path / "solar.sqlite3")
    db.initialize()
    received = datetime(2026, 12, 19, 12, tzinfo=timezone.utc)
    db.save_observations([
        Observation("f107", 100.0, "sfu", datetime(2026, 11, 30, 23, tzinfo=timezone.utc),
                    received, "NOAA"),
        Observation("f107", 120.0, "sfu", datetime(2026, 12, 1, 0, tzinfo=timezone.utc),
                    received, "NOAA"),
        Observation("f107", 140.0, "sfu", datetime(2026, 12, 20, 0, tzinfo=timezone.utc),
                    received, "NOAA"),
        Observation("f107", 999.0, "sfu", datetime(2026, 12, 21, 0, tzinfo=timezone.utc),
                    received, "NOAA", kind=DataKind.FORECAST),
    ])

    rows = db.monthly_statistics("f107")

    assert rows == [
        {"month": "2026-11", "count": 1, "minimum": 100.0, "average": 100.0, "maximum": 100.0},
        {"month": "2026-12", "count": 2, "minimum": 120.0, "average": 130.0, "maximum": 140.0},
    ]
    assert db.monthly_statistics("f107", since="2026-12-01T00:00:00+00:00")[0]["count"] == 2


def test_solar_region_history_upserts_by_observation_date_and_region(tmp_path):
    db = Database(tmp_path / "solar.sqlite3")
    db.initialize()
    first = {
        "region": 3590, "observed_date": "2026-12-19", "location": "N10E20",
        "area": 420.0, "number_spots": 18, "magnetic_class": "Beta-Gamma",
    }
    assert db.save_solar_region_history([first], retrieved_at="2026-12-19T01:00:00+00:00") == 1
    updated = {**first, "area": 460.0, "number_spots": 20}
    assert db.save_solar_region_history([updated], retrieved_at="2026-12-19T02:00:00+00:00") == 1
    next_day = {**updated, "observed_date": "2026-12-20"}
    db.save_solar_region_history([next_day], retrieved_at="2026-12-20T01:00:00+00:00")

    history = db.list_solar_region_history(region=3590)

    assert len(history) == 2
    assert history[0]["observed_date"] == "2026-12-20"
    assert history[1]["area"] == 460.0
    assert history[1]["number_spots"] == 20
    assert history[1]["retrieved_at"] == "2026-12-19T02:00:00+00:00"


def test_solar_region_history_rejects_duplicate_and_invalid_region(tmp_path):
    import pytest

    db = Database(tmp_path / "solar.sqlite3")
    db.initialize()
    item = {"region": 3590, "observed_date": "2026-12-19"}
    with pytest.raises(ValueError):
        db.save_solar_region_history([item, item], retrieved_at="2026-12-19T01:00:00+00:00")
    with pytest.raises(ValueError):
        db.save_solar_region_history(
            [{**item, "region": True}], retrieved_at="2026-12-19T01:00:00+00:00"
        )
    assert db.list_solar_region_history() == []
