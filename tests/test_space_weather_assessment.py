from datetime import datetime, timezone

from solar_wind.analysis.space_weather_assessment import (
    assess_space_weather, geomagnetic_level, solar_radiation_level, xray_level,
)


def test_geomagnetic_noaa_g_scale_thresholds():
    assert geomagnetic_level(4.0)[0] == "G0 · без бури"
    assert geomagnetic_level(5.0)[0] == "G1 · слабая"
    assert geomagnetic_level(6.0)[0] == "G2 · умеренная"
    assert geomagnetic_level(7.0)[0] == "G3 · сильная"
    assert geomagnetic_level(8.0)[0] == "G4 · очень сильная"
    assert geomagnetic_level(9.0)[0] == "G5 · экстремальная"


def test_xray_radio_blackout_thresholds():
    assert xray_level(1e-6)[0] == "R0 · ниже порога R1"
    assert xray_level(1e-5)[0].startswith("R1")
    assert xray_level(5e-5)[0].startswith("R2")
    assert xray_level(1e-4)[0].startswith("R3")
    assert xray_level(1e-3)[0].startswith("R4")
    assert xray_level(2e-3)[0].startswith("R5")


def test_assessment_discloses_stale_data_and_health_limitations():
    now = datetime(2026, 12, 19, 12, tzinfo=timezone.utc)
    snapshot = {
        "metrics": {
            "kp": {"value": 6, "observed_at": "2026-12-19T00:00:00+00:00"},
            "xray": {"value": 1e-6},
            "bz": {"value": -12},
            "bt": {"value": 15},
            "wind_speed": {"value": 500},
        },
        "flare_events": [],
    }

    result = assess_space_weather(snapshot, now=now)

    assert "G2" in result["geomagnetic"]
    assert "устарел" in result["source"]
    assert "не доказывает серьёзный медицинский риск" in result["health"]
    assert "Нет измерения протонного потока" in result["health"]


def test_missing_kp_is_not_reported_as_quiet_conditions():
    result = assess_space_weather({"metrics": {}})
    assert result["geomagnetic"] == "Нет оценки"



def test_solar_radiation_noaa_s_scale_thresholds():
    assert solar_radiation_level(0.5)[0] == "S0 · ниже порога S1"
    assert solar_radiation_level(10)[0].startswith("S1")
    assert solar_radiation_level(100)[0].startswith("S2")
    assert solar_radiation_level(1000)[0].startswith("S3")
    assert solar_radiation_level(10000)[0].startswith("S4")
    assert solar_radiation_level(100000)[0].startswith("S5")


def test_assessment_uses_measured_goes_proton_flux_for_health_context():
    result = assess_space_weather({
        "metrics": {"proton_flux": {"value": 25, "observed_at": "2026-12-19T12:00:00+00:00"}}
    }, now=datetime(2026, 12, 19, 12, tzinfo=timezone.utc))
    assert result["particle_radiation"].startswith("S1")
    assert "авиации" in result["health"]



def test_stale_proton_flux_is_not_presented_as_current_exposure():
    result = assess_space_weather({
        "metrics": {
            "proton_flux": {
                "value": 500,
                "observed_at": "2026-12-19T00:00:00+00:00",
            }
        }
    }, now=datetime(2026, 12, 19, 12, tzinfo=timezone.utc))
    assert result["particle_radiation"].startswith("Устаревшие данные")
    assert "нельзя" in result["health"].casefold()


def test_active_region_summary_uses_reported_magnetic_classes():
    result = assess_space_weather({
        "metrics": {},
        "active_regions": [
            {"region": 4321, "magnetic_class": "Beta-Gamma-Delta"},
            {"region": 4322, "magnetic_class": "Alpha"},
        ],
    })
    assert "активных областей 2" in result["active_regions"]
    assert "Beta-Gamma-Delta" in result["active_regions"]


def test_forecast_g_scale_maps_kp_9_minus_to_g4():
    from solar_wind.ui.space_weather_pages import _forecast_g_scale

    assert _forecast_g_scale({"kp": 8.67}) == "G4"
    assert _forecast_g_scale({"kp": 9.0}) == "G5"
