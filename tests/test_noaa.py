from datetime import UTC, datetime

from solar_wind.data.providers.noaa import (
    flare_class,
    parse_flare_events,
    parse_kp_forecast,
    parse_live_payloads,
)


def test_parse_current_noaa_products():
    payloads = {
        "mag": [{"time_tag": "2026-12-19 10:01:00", "active": True,
                 "source": "DSCOVR", "bt": 8.2, "bz_gsm": -6.1}],
        "wind": [{"time_tag": "2026-12-19 10:01:00", "active": True,
                  "source": "DSCOVR", "proton_speed": 510, "proton_density": 4.2,
                  "proton_temperature": 120000}],
        "kp": [{"time_tag": "2026-12-19 09:00:00", "Kp": 4.33}],
        "xray": [{"time_tag": "2026-12-19 10:01:00", "flux": 2.5e-5,
                  "satellite": 19}],
    }
    result = parse_live_payloads(
        payloads, fetched_at=datetime(2026, 12, 19, 10, 2, tzinfo=UTC)
    )
    assert result.metrics["wind_speed"].value == 510
    assert result.metrics["bz"].value == -6.1
    assert result.metrics["kp"].value == 4.33
    assert result.metrics["xray"].value == 2.5e-5
    assert result.metrics["wind_speed"].source == "DSCOVR"


def test_invalid_and_missing_values_are_not_zero():
    result = parse_live_payloads({"wind": [{"time_tag": "2026-12-19 10:00:00",
                                            "proton_speed": "bad"}]})
    assert result.metrics["wind_speed"].value is None


def test_flare_class_boundaries():
    assert flare_class(1e-4) == "X1.0"
    assert flare_class(2e-5) == "M2.0"
    assert flare_class(3e-6) == "C3.0"
    assert flare_class(2e-7) == "B2.0"
    assert flare_class(1e-9) == "<A1"
    assert flare_class(None) == "Нет данных"


def test_parse_official_flare_catalog():
    events = parse_flare_events([{
        "begin_time": "2026-12-18T12:10:00Z",
        "begin_class": "B1.5",
        "max_time": "2026-12-18T12:19:00Z",
        "max_class": "B5.7",
        "max_xrlong": 5.78e-7,
        "end_time": "2026-12-18T12:25:00Z",
        "end_class": "B3.5",
        "satellite": 18,
    }, {"begin_time": None}])
    assert len(events) == 1
    assert events[0]["max_class"] == "B5.7"
    assert events[0]["satellite"] == "18"


def test_flare_events_are_sorted_newest_first():
    rows = [
        {"begin_time": "a", "max_time": "2026-12-17T10:00:00Z", "end_time": "b"},
        {"begin_time": "c", "max_time": "2026-12-18T10:00:00Z", "end_time": "d"},
    ]
    events = parse_flare_events(rows)
    assert events[0]["max_time"] == "2026-12-18T10:00:00Z"



def test_fetch_snapshot_reports_client_initialization_error(monkeypatch):
    from solar_wind.data.providers import noaa

    def broken_client(**_kwargs):
        raise RuntimeError("proxy configuration is invalid")

    monkeypatch.setattr(noaa.httpx, "Client", broken_client)
    result = noaa.fetch_live_snapshot(timeout=1)

    assert result.metrics["wind_speed"].value is None
    assert "connection" in result.errors
    assert "proxy configuration is invalid" in result.errors["connection"]



def test_parse_goes_integral_proton_flux_for_s_scale():
    result = parse_live_payloads({
        "protons": [
            {"time_tag": "2026-12-19T10:00:00Z", "energy": ">=10 MeV", "flux": 12.5},
            {"time_tag": "2026-12-19T10:01:00Z", "energy": ">=50 MeV", "flux": 1.2},
        ]
    })
    assert result.metrics["proton_flux"].value == 12.5
    assert result.metrics["proton_flux"].unit == "pfu"
    assert result.proton_history == [
        {"time_tag": "2026-12-19T10:00:00Z", "flux": 12.5}
    ]



def test_parse_three_day_kp_forecast_separates_predicted_from_observed():
    rows = [
        {"time_tag": "2026-12-19T09:00:00", "kp": 2.67, "observed": "observed"},
        {"time_tag": "2026-12-19T12:00:00", "kp": 2.67, "observed": "estimated"},
        {"time_tag": "2026-12-20T21:00:00", "kp": 5.0, "observed": "predicted", "noaa_scale": "G1"},
        {"time_tag": "2026-12-21T00:00:00", "kp": 10, "observed": "predicted"},
        {"time_tag": "bad", "kp": 4, "observed": "predicted"},
    ]
    forecast = parse_kp_forecast(rows)
    assert [point["status"] for point in forecast] == ["estimated", "predicted"]
    assert forecast[1]["kp"] == 5.0
    assert forecast[1]["noaa_scale"] == "G1"


def test_live_snapshot_contains_noaa_forecast_series():
    result = parse_live_payloads({
        "kp_forecast": [
            {"time_tag": "2026-12-20T21:00:00", "kp": 5.0,
             "observed": "predicted", "noaa_scale": "G1"}
        ]
    }, fetched_at=datetime(2026, 12, 19, 12, tzinfo=UTC))
    assert result.kp_forecast[0]["kp"] == 5.0
    assert result.as_dict()["kp_forecast"][0]["noaa_scale"] == "G1"


def test_saved_noaa_goes_endpoint_fixture_covers_all_products():
    import json
    from pathlib import Path

    fixture_path = Path(__file__).parent / "fixtures" / "noaa" / "products.json"
    payloads = json.loads(fixture_path.read_text(encoding="utf-8"))
    expected_products = {"mag", "wind", "kp", "kp_forecast", "xray", "protons", "flares"}
    assert set(payloads) == expected_products

    result = parse_live_payloads(
        payloads, fetched_at=datetime(2026, 12, 19, 10, 2, tzinfo=UTC)
    )
    assert result.metrics["wind_speed"].value == 510
    assert result.metrics["bt"].value == 8.2
    assert result.metrics["bz"].value == -6.1
    assert result.metrics["kp"].value == 4.33
    assert result.metrics["xray"].value == 2.5e-5
    assert result.metrics["proton_flux"].value == 12.5
    assert result.kp_forecast[0]["status"] == "predicted"
    assert result.flare_events[0]["max_class"] == "M2.5"


def test_noaa_parser_handles_empty_and_changed_endpoint_schemas():
    result = parse_live_payloads({
        "mag": [],
        "wind": {"unexpected": "object"},
        "kp": [{"timestamp": None, "Kp": "not-a-number"}],
        "kp_forecast": {"data": []},
        "xray": [{"time_tag": "bad", "flux": "NaN"}],
        "protons": None,
        "flares": [{"begin_time": "bad", "max_time": None, "end_time": "bad"}],
    })
    assert all(metric.value is None for metric in result.metrics.values())
    assert result.kp_history == []
    assert result.kp_forecast == []
    assert result.xray_history == []
    assert result.proton_history == []
    assert result.flare_events == []

def test_fetch_snapshot_retries_each_product_and_keeps_partial_success(monkeypatch):
    import httpx

    from solar_wind.data.providers import noaa

    calls = []

    class FakeClient:
        def __enter__(self):
            return self

        def __exit__(self, *_args):
            return False

    def fake_get_json_with_retry(client, url):
        assert isinstance(client, FakeClient)
        calls.append(url)
        if url.endswith(noaa.ENDPOINTS["wind"]):
            raise httpx.ConnectError("temporary wind outage")
        if url.endswith(noaa.ENDPOINTS["mag"]):
            return [{"time_tag": "2026-12-19T10:01:00Z", "active": True,
                     "bt": 8.2, "bz_gsm": -6.1}]
        return []

    monkeypatch.setattr(noaa, "normalize_proxy_environment", lambda: None)
    monkeypatch.setattr(noaa.httpx, "Client", lambda **_kwargs: FakeClient())
    monkeypatch.setattr(noaa, "get_json_with_retry", fake_get_json_with_retry)

    result = noaa.fetch_live_snapshot(timeout=1)

    assert len(calls) == len(noaa.ENDPOINTS)
    assert result.metrics["bt"].value == 8.2
    assert result.metrics["bz"].value == -6.1
    assert result.metrics["wind_speed"].value is None
    assert set(result.errors) == {"wind"}
    assert "temporary wind outage" in result.errors["wind"]


def test_live_metric_timestamps_are_normalized_to_explicit_utc():
    from solar_wind.analysis.freshness import age_seconds

    payloads = {"wind": [{"time_tag": "2026-12-19 10:01:00", "proton_speed": 510}]}
    result = parse_live_payloads(payloads, fetched_at=datetime(2026, 12, 19, 10, 6, tzinfo=UTC))
    stamp = result.metrics["wind_speed"].observed_at
    assert stamp == "2026-12-19T10:01:00+00:00"
    assert age_seconds(stamp, now=datetime(2026, 12, 19, 10, 6, tzinfo=UTC)) == 300


def test_unparsable_metric_time_is_unknown_not_fresh():
    result = parse_live_payloads({"wind": [{"time_tag": "мусор", "proton_speed": 510}]})
    assert result.metrics["wind_speed"].observed_at is None
