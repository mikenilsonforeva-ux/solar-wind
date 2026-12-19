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
