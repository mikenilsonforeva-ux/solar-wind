from solar_wind.analysis.solar_cycles import align_cycle_months


def test_cycle_alignment_uses_official_minimum_months_and_preserves_gaps():
    records = [
        {"month": "1996-08", "metric": "F10.7", "average": 68.0,
         "count": 30, "source": "GFZ"},
        {"month": "1996-10", "metric": "F10.7", "average": 72.0,
         "count": 31, "source": "GFZ"},
        {"month": "2008-12", "metric": "F10.7", "average": 69.0,
         "count": 31, "source": "GFZ"},
    ]

    rows = align_cycle_months(records, metric="F10.7", months_after_minimum=3)

    cycle23 = [row for row in rows if row["cycle"] == 23]
    cycle24 = [row for row in rows if row["cycle"] == 24]
    assert [row["calendar_month"] for row in cycle23] == [
        "1996-08", "1996-09", "1996-10"
    ]
    assert [row["value"] for row in cycle23] == [68.0, None, 72.0]
    assert [row["count"] for row in cycle23] == [30, 0, 31]
    assert cycle24[0]["value"] == 69.0
    assert cycle24[1]["value"] is None


def test_cycle_alignment_filters_other_metrics_and_validates_horizon():
    records = [
        {"month": "2019-12", "metric": "Ap", "average": 12.0, "count": 31},
        {"month": "2019-12", "metric": "F10.7", "average": 70.0, "count": 31},
    ]
    rows = align_cycle_months(records, metric="Ap", months_after_minimum=1)
    cycle25 = next(row for row in rows if row["cycle"] == 25)
    assert cycle25["value"] == 12.0
    try:
        align_cycle_months(records, metric="Ap", months_after_minimum=0)
    except ValueError as exc:
        assert "от 1 до 180" in str(exc)
    else:
        raise AssertionError("invalid comparison horizon was accepted")
