from solar_wind.data.database import Database
from solar_wind.data.historical_archive import HistoricalIndexArchive


def test_historical_archive_persists_months_and_resumes_per_metric(tmp_path):
    db = Database(tmp_path / "archive.sqlite3")
    db.initialize()
    calls = []

    def fetcher(year, month):
        calls.append((year, month))
        return {
            "month": f"{year:04d}-{month:02d}",
            "retrieved_at": "2026-12-19T20:00:00+00:00",
            "f107": {"count": 30, "minimum": 70, "average": 100, "maximum": 140,
                     "status_counts": {"def": 28, "now": 2}},
            "ap": None,
            "symh": None,
            "errors": {"ap": "temporary outage", "symh": "timeout"},
        }

    archive = HistoricalIndexArchive(
        db, fetcher=fetcher,
        sunspot_fetcher=lambda y, m: {
            "month": f"{y:04d}-{m:02d}", "summary": None, "error": None,
        },
        smoothed_sunspot_fetcher=lambda y, m: {
            "month": f"{y:04d}-{m:02d}", "summary": None, "error": None,
        },
    )
    first = archive.import_month(2026, 11)
    assert first["f107"]["status"] == "imported"
    assert first["ap"]["status"] == "error"
    assert first["symh"]["status"] == "error"

    rows = db.list_historical_months("F10.7")
    assert len(rows) == 1
    assert rows[0]["count"] == 30
    assert rows[0]["metadata"] == {"status_counts": {"def": 28, "now": 2}}

    # A later failed attempt must not erase the last successful summary.
    archive.import_month(2026, 11)
    rows = db.list_historical_months("F10.7")
    assert len(rows) == 1
    assert rows[0]["average"] == 100
    state = db.list_historical_import_state()
    assert {(item["metric"], item["status"]) for item in state} == {
        ("F10.7", "imported"), ("Ap", "error"), ("SYM-H", "error"),
        ("Sunspot Number", "empty"),
        ("Sunspot Number (13-month smoothed)", "empty")
    }
    assert calls == [(2026, 11), (2026, 11)]


def test_historical_archive_range_is_sequential_and_bounded(tmp_path):
    db = Database(tmp_path / "archive.sqlite3")
    db.initialize()
    calls = []

    def fetcher(year, month):
        calls.append((year, month))
        return {"month": f"{year:04d}-{month:02d}", "errors": {}}

    archive = HistoricalIndexArchive(
        db, fetcher=fetcher,
        sunspot_fetcher=lambda y, m: {
            "month": f"{y:04d}-{m:02d}", "summary": None, "error": None,
        },
        smoothed_sunspot_fetcher=lambda y, m: {
            "month": f"{y:04d}-{m:02d}", "summary": None, "error": None,
        },
    )
    result = archive.import_range(2024, 11, 2025, 2, max_months=4)
    assert [row["month"] for row in result] == [
        "2024-11", "2024-12", "2025-01", "2025-02"
    ]
    assert calls == [(2024, 11), (2024, 12), (2025, 1), (2025, 2)]


def test_historical_archive_rejects_unbounded_range(tmp_path):
    db = Database(tmp_path / "archive.sqlite3")
    db.initialize()
    archive = HistoricalIndexArchive(
        db, fetcher=lambda *_: {},
        sunspot_fetcher=lambda *_: {"summary": None, "error": None},
        smoothed_sunspot_fetcher=lambda *_: {"summary": None, "error": None},
    )
    try:
        archive.import_range(2000, 1, 2026, 12)
    except ValueError as exc:
        assert "24 месяцев" in str(exc)
    else:
        raise AssertionError("unbounded import range was accepted")



def test_historical_archive_persists_silso_sunspot_metadata(tmp_path):
    db = Database(tmp_path / "silso.sqlite3")
    db.initialize()

    archive = HistoricalIndexArchive(
        db,
        fetcher=lambda *_: {"month": "2026-10", "errors": {}},
        sunspot_fetcher=lambda *_: {
            "month": "2026-10",
            "retrieved_at": "2026-12-19T20:00:00+00:00",
            "summary": {
                "count": 184, "minimum": 125.4, "average": 125.4,
                "maximum": 125.4, "standard_deviation": 12.3,
                "provisional": True, "data_marker": "*",
            },
            "error": None,
        },
        smoothed_sunspot_fetcher=lambda *_: {"summary": None, "error": None},
    )
    outcomes = archive.import_month(2026, 10)
    assert outcomes["sunspots"]["status"] == "imported"
    rows = db.list_historical_months("Sunspot Number")
    assert len(rows) == 1
    assert rows[0]["average"] == 125.4
    assert rows[0]["count"] == 184
    assert rows[0]["metadata"]["standard_deviation"] == 12.3
    assert rows[0]["metadata"]["provisional"] is True



def test_historical_archive_persists_smoothed_silso_series_separately(tmp_path):
    db = Database(tmp_path / "silso-smoothed.sqlite3")
    db.initialize()
    archive = HistoricalIndexArchive(
        db,
        fetcher=lambda *_: {"month": "2024-06", "errors": {}},
        sunspot_fetcher=lambda *_: {"month": "2024-06", "summary": None, "error": None},
        smoothed_sunspot_fetcher=lambda *_: {
            "month": "2024-06",
            "retrieved_at": "2026-12-19T20:00:00+00:00",
            "summary": {
                "count": 30, "minimum": 82.1, "average": 82.1,
                "maximum": 82.1, "standard_deviation": 7.4,
                "provisional": False, "data_marker": "definitive",
            },
            "error": None,
        },
    )
    outcomes = archive.import_month(2024, 6)
    assert outcomes["smoothed_sunspots"]["status"] == "imported"
    rows = db.list_historical_months("Sunspot Number (13-month smoothed)")
    assert len(rows) == 1
    assert rows[0]["average"] == 82.1
    assert rows[0]["metadata"]["standard_deviation"] == 7.4
