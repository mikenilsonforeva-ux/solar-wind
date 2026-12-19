from datetime import date, datetime, timezone

from solar_wind.data.database import Database
from solar_wind.data.historical_import import import_historical_range, iter_months


def _result(month, *, errors=None):
    return {
        "month": month,
        "retrieved_at": datetime(2026, 12, 19, tzinfo=timezone.utc).isoformat(),
        "f107": {"count": 28, "minimum": 90.0, "average": 110.0, "maximum": 130.0,
                 "status_counts": {"def": 28}},
        "ap": {"count": 28, "minimum": 0.0, "average": 12.0, "maximum": 50.0,
               "status_counts": {"def": 28}},
        "symh": {"count": 40000, "minimum": -120.0, "average": -5.0, "maximum": 40.0,
                 "status_counts": {"1": 40000}},
        "errors": errors or {},
    }


def test_historical_monthly_rows_are_idempotent_and_keep_source_metadata(tmp_path):
    db = Database(tmp_path / "archive.sqlite3")
    db.initialize()
    result = _result("2024-02")
    db.save_historical_month(result)
    db.save_historical_month(result)

    rows = db.list_historical_monthly_indices(start_month="2024-02", end_month="2024-02")
    assert len(rows) == 3
    f107 = next(row for row in rows if row["metric"] == "f107")
    symh = next(row for row in rows if row["metric"] == "symh")
    assert f107["sample_count"] == 28
    assert f107["expected_samples"] == 29
    assert f107["coverage_percent"] == 28 / 29 * 100
    assert f107["status_counts"] == {"def": 28}
    assert symh["expected_samples"] == 29 * 24 * 60
    assert f107["state"] == "available"


def test_source_error_does_not_overwrite_previously_saved_success(tmp_path):
    db = Database(tmp_path / "archive.sqlite3")
    db.initialize()
    db.save_historical_month(_result("2026-01"))
    failed = _result("2026-01", errors={"ap": "timeout"})
    failed["ap"] = None
    db.save_historical_month(failed)

    rows = db.list_historical_monthly_indices(start_month="2026-01", end_month="2026-01")
    ap = next(row for row in rows if row["metric"] == "ap")
    assert ap["state"] == "available"
    assert ap["sample_count"] == 28


def test_empty_source_response_is_distinct_from_error(tmp_path):
    db = Database(tmp_path / "archive.sqlite3")
    db.initialize()
    result = _result("2026-03", errors={"f107": "timeout"})
    result["f107"] = None
    db.save_historical_month(result)
    rows = db.list_historical_monthly_indices(start_month="2026-03", end_month="2026-03")
    states = {row["metric"]: row["state"] for row in rows}
    assert states == {"ap": "available", "f107": "error", "symh": "available"}


def test_historical_import_resumes_and_skips_completed_months(tmp_path):
    db = Database(tmp_path / "archive.sqlite3")
    db.initialize()
    calls = []

    def fetch(year, month):
        key = f"{year:04d}-{month:02d}"
        calls.append(key)
        return _result(key)

    first = import_historical_range(db, 2026, 2026, fetch_month=fetch)
    assert first["downloaded"] == 12
    assert len(calls) == 12

    second = import_historical_range(db, 2026, 2026, fetch_month=fetch)
    assert second["skipped"] == 12
    assert len(calls) == 12


def test_historical_import_retries_months_with_source_errors(tmp_path):
    db = Database(tmp_path / "archive.sqlite3")
    db.initialize()
    calls = []

    def fetch(year, month):
        calls.append(month)
        if month == 1 and len(calls) == 1:
            return _result("2026-01", errors={"symh": "temporary"})
        return _result(f"{year:04d}-{month:02d}")

    first = import_historical_range(db, 2026, 2026, fetch_month=fetch)
    assert first["with_errors"] == 1
    assert calls == list(range(1, 13))

    second = import_historical_range(db, 2026, 2026, fetch_month=fetch)
    assert second["downloaded"] == 1
    assert second["skipped"] == 11
    assert calls.count(1) == 2


def test_import_can_stop_before_starting_next_month(tmp_path):
    db = Database(tmp_path / "archive.sqlite3")
    db.initialize()
    calls = []

    def fetch(year, month):
        calls.append(month)
        return _result(f"{year:04d}-{month:02d}")

    result = import_historical_range(
        db, 2026, 2026, fetch_month=fetch,
        is_cancelled=lambda: len(calls) >= 2,
    )
    assert result["cancelled"] is True
    assert calls == [1, 2]
    assert len(db.list_historical_monthly_indices()) == 6



def test_month_iterator_never_includes_future_months():
    assert list(iter_months(2026, 2026, today=date(2026, 3, 15))) == [
        "2026-01", "2026-02", "2026-03",
    ]


def test_empty_provider_result_is_recorded_as_empty_not_error(tmp_path):
    db = Database(tmp_path / "archive.sqlite3")
    db.initialize()
    result = _result("2026-04")
    result["f107"] = None
    db.save_historical_month(result)
    rows = db.list_historical_monthly_indices(start_month="2026-04", end_month="2026-04")
    f107 = next(row for row in rows if row["metric"] == "f107")
    assert f107["state"] == "empty"
    assert f107["error"] is None
