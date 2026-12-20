from solar_wind.analysis.event_linking import (
    AMBIGUOUS,
    MATCHED,
    UNAVAILABLE,
    UNMATCHED,
    link_flares,
)
from solar_wind.data.providers import donki
from solar_wind.data.providers.donki import noaa_region_number, parse_flr


def _goes(peak, cls="M2.0"):
    return {"max_time": peak, "max_class": cls}


def _flr(peak, cls="M2.1", region=13590, fid="F1", linked=()):
    return {"id": fid, "peak_time": peak, "class_type": cls, "region": region,
            "source_location": "N10E20", "linked_events": list(linked)}


def test_unique_match_gets_region_and_cme():
    goes = [_goes("2026-12-18T12:19:00Z")]
    flr = [_flr("2026-12-18T12:22Z", linked=["2026-12-18T12:30:00-CME-001"])]
    cme = [{"id": "2026-12-18T12:48:00-CME-002", "linked_events": ["F1"]}]
    result, = link_flares(goes, flr, cme)
    assert result["link_status"] == MATCHED and result["region"] == 13590
    assert result["cme_ids"] == ["2026-12-18T12:30:00-CME-001", "2026-12-18T12:48:00-CME-002"]
    assert "region" not in goes[0]  # исходные данные не изменяются


def test_class_letter_and_time_tolerance_must_match():
    goes = [_goes("2026-12-18T12:19:00Z")]
    assert link_flares(goes, [_flr("2026-12-18T12:19Z", cls="C5.0")])[0]["link_status"] == UNMATCHED
    assert link_flares(goes, [_flr("2026-12-18T13:19Z")])[0]["link_status"] == UNMATCHED


def test_ambiguity_is_not_resolved_by_guessing():
    two_candidates = [_flr("2026-12-18T12:18Z", fid="A", region=1),
                      _flr("2026-12-18T12:21Z", fid="B", region=2)]
    result, = link_flares([_goes("2026-12-18T12:19:00Z")], two_candidates)
    assert result["link_status"] == AMBIGUOUS and result["region"] is None
    shared = link_flares([_goes("2026-12-18T12:19:00Z"), _goes("2026-12-18T12:24:00Z")],
                         [_flr("2026-12-18T12:21Z")])
    assert [r["link_status"] for r in shared] == [AMBIGUOUS, AMBIGUOUS]


def test_donki_unavailable_keeps_flares_visible():
    result, = link_flares([_goes("2026-12-18T12:19:00Z")], None)
    assert result["link_status"] == UNAVAILABLE and result["max_class"] == "M2.0"
    assert link_flares([], []) == []


def test_parse_flr_normalises_region_and_ignores_bad_rows():
    rows = [{"flrID": "F1", "peakTime": "2026-12-18T12:19Z", "classType": "M2.1",
             "sourceLocation": "N10E20", "activeRegionNum": 13590,
             "linkedEvents": [{"activityID": "C-CME-001"}, {}]},
            {"peakTime": None}, "мусор"]
    event, = parse_flr(rows)
    assert event["region"] == 3590 and event["linked_events"] == ["C-CME-001"]
    assert parse_flr({"error": 1}) == []
    assert noaa_region_number(4300) == 4300 and noaa_region_number(0) is None


def test_donki_cache_avoids_repeated_requests_and_does_not_cache_failures(monkeypatch):
    now = [0.0]
    monkeypatch.setattr(donki, "_clock", lambda: now[0])
    donki._cache.clear()
    calls = []

    def loader():
        calls.append(1)
        if len(calls) == 1:
            raise RuntimeError("429")
        return ["ok"]

    try:
        donki._cached("k", 900, loader)
    except RuntimeError:
        pass
    assert donki._cached("k", 900, loader) == ["ok"]
    now[0] = 899
    assert donki._cached("k", 900, loader) == ["ok"] and len(calls) == 2
    now[0] = 901
    donki._cached("k", 900, loader)
    assert len(calls) == 3
