from datetime import datetime, timedelta, timezone

from solar_wind.analysis.alerts import AlertEngine, AlertThresholds

NOW = datetime(2026, 12, 19, 12, 0, tzinfo=timezone.utc)


def _flare(minutes_ago, flux, cls="M7.0"):
    peak = NOW - timedelta(minutes=minutes_ago)
    return {"max_time": peak.strftime("%Y-%m-%dT%H:%MZ"), "max_xrlong": flux,
            "max_class": cls, "satellite": "19"}


def test_flare_alert_threshold_age_and_dedup():
    engine = AlertEngine()
    snapshot = {"flare_events": [
        _flare(20, 7e-5), _flare(30, 2e-5, "M2.0"), _flare(600, 9e-5, "M9.0"),
    ]}
    first = engine.evaluate(snapshot, NOW)
    assert [e.kind for e in first] == ["flare"] and "M7.0" in first[0].title
    assert first[0].data_kind == "измерение"
    assert engine.evaluate(snapshot, NOW + timedelta(minutes=1)) == []


def test_flare_alert_includes_linked_region_when_known():
    snapshot = {"flare_events": [{**_flare(10, 6e-5), "region": 4300}]}
    assert "4300" in AlertEngine().evaluate(snapshot, NOW)[0].message


def test_flare_alert_includes_exact_noaa_srs_context():
    snapshot = {
        "flare_events": [{**_flare(10, 6e-5), "region": 4300}],
        "active_regions": [{
            "region": 4300, "observed_date": "2026-12-19", "area": 315,
            "number_spots": 14, "magnetic_class": "Beta-Gamma-Delta",
        }],
    }
    event, = AlertEngine().evaluate(snapshot, NOW)
    assert "SRS от 2026-12-19" in event.message
    assert "площадь 315" in event.message
    assert "пятен 14" in event.message
    assert "Beta-Gamma-Delta" in event.message


def test_flare_alert_does_not_guess_region_context():
    snapshot = {
        "flare_events": [{**_flare(10, 6e-5), "region": 4300}],
        "active_regions": [{"region": 4301, "magnetic_class": "Beta-Gamma"}],
    }
    event, = AlertEngine().evaluate(snapshot, NOW)
    assert "4300" in event.message
    assert "SRS" not in event.message
    assert "магнитный класс" not in event.message


def test_flare_alert_ignores_invalid_srs_fields():
    snapshot = {
        "flare_events": [{**_flare(10, 6e-5), "region": 4300}],
        "active_regions": [{
            "region": 4300, "area": float("nan"), "number_spots": True,
            "magnetic_class": " ", "observed_date": "",
        }],
    }
    event, = AlertEngine().evaluate(snapshot, NOW)
    assert "SRS" not in event.message
    assert "площадь" not in event.message


def test_geomagnetic_alert_uses_measured_kp_and_ignores_stale():
    kp = {"value": 5.33, "observed_at": "2026-12-19 09:00:00"}
    event, = AlertEngine().evaluate({"metrics": {"kp": kp}}, NOW)
    assert event.kind == "geomagnetic" and "G1" in event.title
    stale = {"value": 6.0, "observed_at": "2026-12-19 02:00:00"}
    assert AlertEngine().evaluate({"metrics": {"kp": stale}}, NOW) == []
    quiet = {"value": 3.0, "observed_at": "2026-12-19 09:00:00"}
    assert AlertEngine().evaluate({"metrics": {"kp": quiet}}, NOW) == []
    assert AlertEngine().evaluate({"metrics": {"kp": {"value": None}}}, NOW) == []


def _mag(values, step=1):
    start = NOW - timedelta(minutes=step * (len(values) - 1))
    return [{"time_tag": (start + timedelta(minutes=step * i)).isoformat(), "bz": bz}
            for i, bz in enumerate(values)]


def test_bz_requires_sustained_run_ending_now():
    engine = AlertEngine()
    short = {"mag_history": _mag([-12] * 20)}
    assert engine.evaluate(short, NOW) == []
    sustained = {"mag_history": _mag([2, 3] + [-12] * 35)}
    event, = engine.evaluate(sustained, NOW)
    assert event.kind == "bz"
    assert engine.evaluate(sustained, NOW) == []


def test_bz_gap_or_recovery_breaks_the_run_and_old_data_ignored():
    assert AlertEngine().evaluate({"mag_history": _mag([-12] * 35 + [1])}, NOW) == []
    assert AlertEngine().evaluate({"mag_history": _mag([-12] * 20 + [None] * 3 + [-12] * 20)}, NOW) == []
    assert AlertEngine().evaluate({"mag_history": _mag([-12] * 40)},
                                  NOW + timedelta(hours=1)) == []
    assert AlertEngine().evaluate({"mag_history": [{"time_tag": "мусор", "bz": -20}]}, NOW) == []


def test_cme_alert_is_labelled_as_model_forecast():
    cme = {"id": "X-CME-001", "start_time": "2026-12-18T20:00Z", "speed": 900.0,
           "earth_directed_model": True, "forecast_arrival": "2026-12-21T04:00Z"}
    event, = AlertEngine().evaluate({"cme": [cme]}, NOW)
    assert event.data_kind == "прогноз модели" and "не наблюдение" in event.message
    assert AlertEngine().evaluate({"cme": [{**cme, "earth_directed_model": False}]}, NOW) == []
    assert AlertEngine().evaluate({"cme": [{**cme, "start_time": "2026-12-10T00:00Z"}]}, NOW) == []


def test_custom_thresholds_and_garbage_snapshot():
    engine = AlertEngine(AlertThresholds(min_flare_flux=1e-5))
    assert len(engine.evaluate({"flare_events": [_flare(5, 2e-5, "M2.0")]}, NOW)) == 1
    assert AlertEngine().evaluate({}, NOW) == []
    assert AlertEngine().evaluate({"flare_events": [{"max_time": "x"}], "cme": [{}]}, NOW) == []
