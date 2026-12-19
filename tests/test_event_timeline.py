from solar_wind.analysis.event_timeline import build_event_timeline


def test_timeline_uses_explicit_donki_links_and_keeps_model_arrival_separate():
    flares = [{
        "begin_time": "2026-12-19T10:00:00Z",
        "max_time": "2026-12-19T10:05:00Z",
        "max_class": "M2.0",
        "region": 3590,
        "cme_ids": ["CME-1"],
        "link_status": "matched",
    }]
    cmes = [{
        "id": "CME-1",
        "start_time": "2026-12-19T10:20:00Z",
        "speed": 850.0,
        "forecast_arrival": "2026-12-21T02:00:00Z",
    }]
    row, = build_event_timeline(flares, cmes)
    assert row["kind"] == "linked"
    assert row["relation"] == "Явная связь CME в DONKI"
    assert row["arrival"] == "2026-12-21T02:00:00Z"
    assert row["flare_match"] == "совпадение по времени и классу"


def test_timeline_does_not_infer_link_from_nearby_timestamps():
    flares = [{
        "begin_time": "2026-12-19T10:00:00Z",
        "max_time": "2026-12-19T10:05:00Z",
        "max_class": "X1.0",
        "cme_ids": [],
        "link_status": "unmatched",
    }]
    cmes = [{"id": "CME-2", "start_time": "2026-12-19T10:06:00Z"}]
    rows = build_event_timeline(flares, cmes)
    assert len(rows) == 2
    assert {row["kind"] for row in rows} == {"flare", "cme"}
    assert all(row["relation"] != "Явная связь CME в DONKI" for row in rows)


def test_timeline_preserves_ambiguous_and_unavailable_flare_states():
    rows = build_event_timeline([
        {"max_time": "2026-12-19T12:00:00Z", "max_class": "C1.0",
         "link_status": "ambiguous"},
        {"max_time": "2026-12-19T11:00:00Z", "max_class": "M1.0",
         "link_status": "unavailable"},
    ], [])
    assert rows[0]["flare_match"] == "неоднозначно"
    assert rows[1]["flare_match"] == "DONKI недоступен"


def test_timeline_sorts_newest_first_and_handles_empty_inputs():
    rows = build_event_timeline(
        [{"max_time": "2026-12-18T10:00:00Z", "link_status": "unmatched"}],
        [{"id": "CME-3", "start_time": "2026-12-19T10:00:00Z"}],
    )
    assert rows[0]["kind"] == "cme"
    assert build_event_timeline(None, None) == []
