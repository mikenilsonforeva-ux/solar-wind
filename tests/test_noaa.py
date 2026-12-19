from datetime import datetime, timezone

from solar_wind.data.providers.noaa import flare_class, parse_live_payloads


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
        payloads, fetched_at=datetime(2026, 12, 19, 10, 2, tzinfo=timezone.utc)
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
    assert flare_class(1e-9) == "<A1"\n    assert flare_class(None) == "Нет данных"
