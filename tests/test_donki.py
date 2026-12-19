from solar_wind.data.providers.donki import parse_cme


def test_parse_cme_uses_most_accurate_analysis_and_enlil_arrival():
    rows = [{
        "activityID": "2026-12-18T12:00:00-CME-001",
        "startTime": "2026-12-18T12:00Z",
        "sourceLocation": "N10E20",
        "activeRegionNum": 4300,
        "linkedEvents": [{"activityID": "2026-12-18T11:50:00-FLR-001"}],
        "cmeAnalyses": [
            {"isMostAccurate": False, "speed": 300, "type": "S", "halfAngle": 20},
            {"isMostAccurate": True, "speed": 850.5, "type": "C", "halfAngle": 35,
             "enlilList": [{"estimatedShockArrivalTime": "2026-12-21T04:00Z", "isEarthGB": True}]},
        ],
    }, {"startTime": "2026-12-17T01:00Z"}, {"activityID": "no-time"}]
    events = parse_cme(rows)
    assert len(events) == 2
    first = events[0]
    assert first["speed"] == 850.5 and first["type"] == "C"
    assert first["region"] == 4300
    assert first["forecast_arrival"] == "2026-12-21T04:00Z"
    assert first["earth_directed_model"] is True
    assert first["linked_events"] == ["2026-12-18T11:50:00-FLR-001"]
    assert events[1]["speed"] is None and events[1]["region"] is None


def test_parse_cme_rejects_non_list():
    assert parse_cme({"error": "rate limit"}) == []


def test_donki_cache_returns_last_successful_value_after_refresh_failure(monkeypatch):
    import solar_wind.data.providers.donki as donki

    now = [100.0]
    monkeypatch.setattr(donki, "_clock", lambda: now[0])
    donki._cache.clear()
    donki._cache_errors.clear()

    assert donki._cached("test:7", 5.0, lambda: [{"id": "known-good"}]) == [
        {"id": "known-good"}
    ]
    now[0] = 110.0

    def unavailable():
        raise RuntimeError("service unavailable")

    assert donki._cached("test:7", 5.0, unavailable) == [{"id": "known-good"}]
    status = donki.cache_status("test:7")
    assert status["stale"] is True
    assert status["age_seconds"] == 10.0
    assert status["error"] == "RuntimeError: service unavailable"


def test_donki_cache_still_raises_when_no_successful_value_exists(monkeypatch):
    import pytest
    import solar_wind.data.providers.donki as donki

    donki._cache.clear()
    donki._cache_errors.clear()

    def unavailable():
        raise RuntimeError("service unavailable")

    with pytest.raises(RuntimeError, match="service unavailable"):
        donki._cached("empty:7", 5.0, unavailable)
