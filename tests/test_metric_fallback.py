from solar_wind.ui.metric_display import metric_for_display


def test_metric_for_display_prefers_live_value_over_archive():
    live = {"value": 7.5, "observed_at": "2026-12-19T10:00:00Z", "source": "NOAA"}
    archived = {"value": 3.2, "observed_at": "2026-12-18T10:00:00Z", "source": "archive"}

    assert metric_for_display(live, archived) == live


def test_metric_for_display_falls_back_to_latest_archived_value():
    live = {"value": None, "unit": "км/с"}
    archived = {
        "value": 512.0,
        "unit": "км/с",
        "observed_at": "2026-12-19T09:00:00+00:00",
        "source": "NOAA SWPC",
    }

    result = metric_for_display(live, archived)

    assert result["value"] == 512.0
    assert result["observed_at"] == archived["observed_at"]
    assert result["source"] == "Локальный архив · NOAA SWPC"
    assert result["unit"] == "км/с"
    assert live["value"] is None


def test_metric_for_display_does_not_invent_value_without_archive():
    live = {"value": None, "unit": "нТл"}

    assert metric_for_display(live) == live
    assert metric_for_display(live, {"value": None}) == live
