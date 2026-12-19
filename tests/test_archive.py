from datetime import datetime, timezone
import json

from solar_wind.data.archive import (
    ARCHIVE_FORMAT, load_archive, write_json_archive,
)
from solar_wind.data.database import Database


def test_json_archive_round_trip_preserves_provenance(tmp_path):
    db = Database(tmp_path / "solar.sqlite3")
    db.initialize()
    now = datetime.now(timezone.utc).isoformat()
    db.save_payload("test", now, "fixture", {})
    rows = [{
        "observed_at": now,
        "received_at": now,
        "metric": "bz",
        "value": -12.5,
        "unit": "nT",
        "source": "NOAA SWPC",
        "kind": "observation",
        "quality": "verified",
    }]
    path = tmp_path / "archive.json"
    write_json_archive(path, rows)

    observations, skipped = load_archive(path)

    assert skipped == 0
    assert len(observations) == 1
    assert observations[0].metric == "bz"
    assert observations[0].value == -12.5
    assert observations[0].source == "NOAA SWPC"
    assert observations[0].quality == "verified"


def test_csv_archive_accepts_exported_history_and_missing_received_at(tmp_path):
    path = tmp_path / "history.csv"
    path.write_text(
        chr(10).join([
            "observed_at,metric,value,unit,source,kind,quality",
            "2026-12-19T00:00:00+00:00,kp,5,,NOAA SWPC,observation,",
        ]) + chr(10),
        encoding="utf-8",
    )

    observations, skipped = load_archive(path)

    assert skipped == 0
    assert observations[0].metric == "kp"
    assert observations[0].value == 5.0
    assert observations[0].received_at.tzinfo is not None


def test_archive_import_skips_duplicates_and_preserves_existing_values(tmp_path):
    db = Database(tmp_path / "solar.sqlite3")
    db.initialize()
    now = datetime.now(timezone.utc)
    from solar_wind.models.observation import Observation

    original = Observation("kp", 2.0, "", now, now, "NOAA")
    duplicate = Observation("kp", 8.0, "", now, now, "NOAA")
    assert db.import_observations([original]) == 1
    assert db.import_observations([duplicate]) == 0
    assert db.list_observations(metric="kp")[0]["value"] == 2.0


def test_json_archive_rejects_unknown_format_version(tmp_path):
    path = tmp_path / "future.json"
    path.write_text(json.dumps({
        "format": ARCHIVE_FORMAT, "version": 999, "observations": []
    }), encoding="utf-8")

    try:
        load_archive(path)
    except ValueError as exc:
        assert "версия" in str(exc)
    else:
        raise AssertionError("Unsupported archive version must be rejected")
