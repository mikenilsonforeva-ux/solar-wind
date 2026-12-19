from solar_wind.analysis.geomagnetic import kp_to_g_scale
from solar_wind.data.providers.geomagnetic import parse_alerts, parse_dst, parse_scales


def test_kp_to_g_scale_boundaries():
    assert kp_to_g_scale(4.33) == 0
    assert kp_to_g_scale(4.67) == 1  # 5-
    assert kp_to_g_scale(5.0) == 1
    assert kp_to_g_scale(6.0) == 2
    assert kp_to_g_scale(8.67) == 4  # 9- всё ещё G4
    assert kp_to_g_scale(9.0) == 5
    assert kp_to_g_scale(None) is None
    assert kp_to_g_scale(12) is None


def test_parse_dst_supports_table_with_header_and_dicts():
    table = [["time_tag", "dst"], ["2026-12-19 02:00:00.000", "-31"],
             ["2026-12-19 01:00:00.000", "-28"], ["2026-12-19 03:00:00.000", "bad"]]
    result = parse_dst(table)
    assert [r["dst"] for r in result] == [-28.0, -31.0]
    assert parse_dst([{"time_tag": "2026-12-19 01:00:00", "dst": -5}])[0]["dst"] == -5.0
    assert parse_dst({"x": 1}) == []


def test_parse_scales_keeps_missing_as_none():
    payload = {"0": {"DateStamp": "2026-12-19", "TimeStamp": "10:00:00",
                     "R": {"Scale": "0"}, "S": {"Scale": None}, "G": {"Scale": "2"}},
               "1": {"G": {"Scale": "9"}}}
    result = parse_scales(payload)
    assert result["current"]["G"] == 2
    assert result["current"]["S"] is None
    assert result["day1"]["G"] is None  # вне диапазона 0–5
    assert parse_scales([]) == {}


def test_parse_alerts_extracts_headline_and_sorts():
    rows = [
        {"product_id": "A30F", "issue_datetime": "2026-12-18 10:00:00.000",
         "message": "Space Weather Message Code: ALTK04\r\nALERT: Geomagnetic K-index of 4\r\n"},
        {"product_id": "EF3A", "issue_datetime": "2026-12-19 08:00:00.000",
         "message": "Serial Number: 1\r\nWATCH: Geomagnetic Storm Category G1 Predicted\r\n"},
        {"issue_datetime": None, "message": "x"},
    ]
    result = parse_alerts(rows)
    assert len(result) == 2
    assert result[0]["headline"] == "WATCH: Geomagnetic Storm Category G1 Predicted"
    assert result[1]["product_id"] == "A30F"
