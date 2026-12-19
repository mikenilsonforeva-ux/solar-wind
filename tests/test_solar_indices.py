from solar_wind.data.providers.solar_indices import parse_ap, parse_f107, parse_symh


def test_parse_f107_filters_invalid_values_and_normalizes_time():
    rows = parse_f107([
        {"time_tag": "2026-12-19T20:00:00", "flux": 105},
        {"time_tag": "2026-12-19T20:00:00", "flux": 106},
        {"time_tag": "bad", "flux": 110},
        {"time_tag": "2026-12-19T21:00:00Z", "flux": -1},
        {"time_tag": "2026-12-19T22:00:00Z", "flux": "NaN"},
    ])
    assert rows == [{"time_tag": "2026-12-19T20:00:00+00:00", "flux": 106.0}]


def test_parse_ap_preserves_status_and_rejects_bad_rows():
    parsed = parse_ap({
        "datetime": ["2026-12-18T12:00:00Z", "bad", "2026-12-19T12:00:00Z"],
        "Ap": [12, 20, 401],
        "status": ["def", "def", "now"],
    })
    assert parsed == [{
        "time_tag": "2026-12-18T12:00:00+00:00",
        "ap": 12.0,
        "status": "def",
    }]


def test_parse_symh_uses_hapi_parameter_names_and_ignores_fill_values():
    payload = {
        "parameters": [
            {"name": "Time"}, {"name": "symHValue"}, {"name": "versionCode"},
        ],
        "data": [
            ["2026-12-19T12:00:00Z", -55, 1],
            ["2026-12-19T12:01:00Z", 99999, 1],
            ["bad", -60, 1],
        ],
    }
    assert parse_symh(payload) == [{
        "time_tag": "2026-12-19T12:00:00+00:00",
        "symh": -55.0,
        "version_code": 1,
    }]


def test_parse_symh_rejects_malformed_hapi_payload():
    assert parse_symh({"data": [["2026-12-19T12:00:00Z", 2]]}) == []
    assert parse_symh([]) == []
