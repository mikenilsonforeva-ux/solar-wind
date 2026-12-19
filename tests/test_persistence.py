from datetime import datetime, timezone

from solar_wind.data.database import Database
from solar_wind.data.persistence import parse_utc, persist_snapshot, snapshot_to_observations
from solar_wind.data.providers.noaa import flare_class, parse_live_payloads

SNAPSHOT = {
    "fetched_at": "2026-12-19T10:02:00+00:00",
    "metrics": {
        "kp": {"value": 5.33, "unit": "", "observed_at": "2026-12-19 09:00:00", "source": "NOAA SWPC"},
        "bz": {"value": None, "unit": "нТл", "observed_at": None, "source": "NOAA SWPC"},
    },
    "kp_history": [{"time_tag": "2026-12-19 09:00:00", "kp": 5.33}],
    "xray_history": [{"time_tag": "2026-12-19 10:01:00", "flux": 2e-6}],
    "geomagnetic": {"dst_history": [{"time_tag": "2026-12-19 09:00:00.000", "dst": -40.0}]},
}


def test_parse_utc_variants():
    assert parse_utc("2026-12-19 10:01:00") == datetime(2026, 12, 19, 10, 1, tzinfo=timezone.utc)
    assert parse_utc("2026-12-19T10:01:00Z").tzinfo is not None
    assert parse_utc("мусор") is None and parse_utc(None) is None


def test_missing_values_are_not_persisted_as_zero(tmp_path):
    names = [o.metric for o in snapshot_to_observations(SNAPSHOT)]
    assert "bz" not in names
    assert {"kp", "g_scale", "xray", "dst"} <= set(names)


def test_persist_is_idempotent_and_series_loadable(tmp_path):
    db = Database(tmp_path / "s.sqlite3")
    db.initialize()
    persist_snapshot(db, SNAPSHOT)
    persist_snapshot(db, SNAPSHOT)
    with db.connect() as conn:
        total = conn.execute("SELECT COUNT(*) FROM observations").fetchone()[0]
    # kp из metrics и kp_history совпадают и сворачиваются upsert-ом: kp, g_scale, xray, dst
    assert total == 4
    assert db.load_series("dst") == [("2026-12-19T09:00:00+00:00", -40.0)]
    kinds = {r["kind"] for r in db.connect().execute("SELECT kind FROM observations")}
    assert kinds == {"observation", "derived"}


def test_flare_class_no_rounding_artifacts():
    assert flare_class(9.96e-6) == "M1.0"
    assert flare_class(9.96e-5) == "X1.0"
    assert flare_class(9.4e-6) == "C9.4"


def test_history_series_prefers_active_satellite_and_keeps_gaps():
    payloads = {
        "wind": [
            {"time_tag": "2026-12-19 10:00:00", "active": True, "proton_speed": 400},
            {"time_tag": "2026-12-19 10:01:00", "active": True, "proton_speed": None},
            {"time_tag": "2026-12-19 10:00:30", "active": False, "proton_speed": 999},
        ],
    }
    result = parse_live_payloads(payloads)
    assert [p["speed"] for p in result.wind_history] == [400, None]


def test_wind_and_imf_history_are_persistable():
    snapshot = {
        "wind_history": [{
            "time_tag": "2026-12-19 10:00:00",
            "speed": 450, "density": 7.5, "temperature": 120000,
        }],
        "mag_history": [{
            "time_tag": "2026-12-19 10:00:00", "bt": 12.0, "bz": -8.0,
        }],
    }
    rows = snapshot_to_observations(snapshot)
    assert {row.metric for row in rows} == {
        "wind_speed", "density", "temperature", "bt", "bz",
    }
    assert all(row.observed_at.tzinfo == timezone.utc for row in rows)
