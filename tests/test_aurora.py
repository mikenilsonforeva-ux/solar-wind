from solar_wind.data.providers.aurora import parse_ovation


def _payload():
    return {
        "Observation Time": "2026-12-19 T20:00:00Z",
        "Forecast Time": "2026-12-19 T20:30:00Z",
        "Data Format": "Test",
        "coordinates": [[lon, lat, (lon + lat) % 100] for lat in range(-90, 91)
                        for lon in range(0, 360, 2)],
    }


def test_parse_ovation_validates_and_summarizes_northern_grid():
    result = parse_ovation(_payload())
    assert result["point_count"] == 181 * 180
    assert result["northern_point_count"] == 91 * 180
    assert result["forecast_time"] == "2026-12-19T20:30:00+00:00"
    assert result["northern_points"]
    assert result["northern_points"][0]["probability"] >= result["northern_points"][-1]["probability"]


def test_parse_ovation_discards_invalid_and_duplicate_coordinates():
    payload = _payload()
    payload["coordinates"] += [[0, 90, 1000], [0, 90, 50], ["bad", 0, 10], [0, 91, 20]]
    result = parse_ovation(payload)
    assert result["point_count"] == 181 * 180
    assert result["northern_points"][0]["probability"] <= 100


def test_parse_ovation_rejects_incomplete_grid():
    payload = _payload()
    payload["coordinates"] = [[0, 0, 10]] * 10
    try:
        parse_ovation(payload)
    except ValueError as exc:
        assert "incomplete" in str(exc)
    else:
        raise AssertionError("incomplete OVATION grid was accepted")


def test_parse_ovation_rejects_missing_timestamp():
    payload = _payload()
    payload["Forecast Time"] = "not-a-time"
    try:
        parse_ovation(payload)
    except ValueError as exc:
        assert "timestamps" in str(exc)
    else:
        raise AssertionError("invalid timestamp was accepted")


def _grid(probability_at):
    return {
        "Observation Time": "2026-12-19T10:00:00Z",
        "Forecast Time": "2026-12-19T10:30:00Z",
        "coordinates": [
            [lon, lat, probability_at(lon, lat)]
            for lon in range(0, 360, 1)
            for lat in range(-90, 91, 5)
        ],
    }


def test_local_node_is_nearest_grid_point_for_moscow():
    from solar_wind.data.providers.aurora import parse_ovation

    payload = _grid(lambda lon, lat: 7 if (lon, lat) == (38, 55) else 0)
    result = parse_ovation(payload, {"latitude": 55.7558, "longitude": 37.6173})
    node = result["local_node"]
    assert (node["latitude"], node["longitude"], node["probability"]) == (55, 38, 7)
    assert node["distance_km"] < 120


def test_local_node_handles_western_longitudes_and_missing_location():
    from solar_wind.data.providers.aurora import parse_ovation

    payload = _grid(lambda lon, lat: 3 if (lon, lat) == (358, 50) else 0)
    node = parse_ovation(payload, {"latitude": 50.9, "longitude": -2.1})["local_node"]
    assert node["longitude"] == -2
    assert parse_ovation(payload)["local_node"] is None
    assert parse_ovation(payload, {"latitude": "bad"})["local_node"] is None
