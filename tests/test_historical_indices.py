from solar_wind.data.providers.historical_indices import (
    _monthly_summary,
    _next_month,
    parse_gfz_series,
)


def test_parse_gfz_ap_and_f107_keeps_status_and_filters_invalid_rows():
    payload = {
        "datetime": [
            "2026-12-01T00:00:00Z",
            "2026-12-02T00:00:00Z",
            "bad",
            "2026-12-04T00:00:00Z",
            "2026-12-05T00:00:00Z",
        ],
        "Ap": [8, 401, 12, "NaN", 16],
        "status": ["def", "def", "def", "def", "now"],
    }
    assert parse_gfz_series(payload, "Ap", "ap") == [
        {
            "time_tag": "2026-12-01T00:00:00+00:00",
            "ap": 8.0,
            "status": "def",
        },
        {
            "time_tag": "2026-12-05T00:00:00+00:00",
            "ap": 16.0,
            "status": "now",
        },
    ]


def test_parse_gfz_fobs_rejects_unreasonable_flux_and_deduplicates():
    payload = {
        "datetime": [
            "2026-12-01T00:00:00Z",
            "2026-12-01T00:00:00Z",
            "2026-12-02T00:00:00Z",
        ],
        "Fobs": [105, 107, -1],
        "status": ["def", "now", "def"],
    }
    assert parse_gfz_series(payload, "Fobs", "f107") == [{
        "time_tag": "2026-12-01T00:00:00+00:00",
        "f107": 107.0,
        "status": "now",
    }]


def test_monthly_summary_reports_coverage_and_source_status_counts():
    summary = _monthly_summary([
        {"ap": 8.0, "status": "def"},
        {"ap": 16.0, "status": "now"},
        {"ap": 24.0, "status": "def"},
    ], "ap", status_field="status")
    assert summary == {
        "count": 3,
        "minimum": 8.0,
        "average": 16.0,
        "maximum": 24.0,
        "status_counts": {"def": 2, "now": 1},
    }


def test_month_boundary_handles_december_and_leap_february():
    assert _next_month(2026, 12).isoformat() == "2027-01-01"
    assert _next_month(2024, 2).isoformat() == "2024-03-01"
