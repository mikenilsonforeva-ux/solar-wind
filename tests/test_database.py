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
