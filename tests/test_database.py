from datetime import datetime, timezone

from solar_wind.data.database import Database
from solar_wind.models.observation import Observation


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
