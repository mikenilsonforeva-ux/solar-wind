import os

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
try:
    from PySide6.QtWidgets import QApplication
except ImportError as exc:
    pytest.skip(f"Qt runtime libraries are unavailable: {exc}", allow_module_level=True)

from datetime import UTC

from solar_wind.ui.aurora_page import AuroraPage
from solar_wind.ui.charts import SeriesChart
from solar_wind.ui.cme_page import CmePage
from solar_wind.ui.geomagnetic_page import GeomagneticPage
from solar_wind.ui.solar_wind_page import SolarWindPage
from solar_wind.ui.space_weather_pages import _forecast_g_scale


@pytest.fixture(scope="module")
def app():
    return QApplication.instance() or QApplication([])


def test_pages_accept_empty_and_partial_snapshots(app):
    for page in (GeomagneticPage(), AuroraPage(), SolarWindPage()):
        page.set_data({})
        page.set_data({"geomagnetic": {"errors": {"dst": "timeout"}}})
        page.grab()
    aurora = AuroraPage()
    aurora.set_data({"point_count": 100, "northern_active_count": 3,
                     "northern_max_probability": 42.0, "northern_points": [],
                     "observation_time": "2026-12-19T20:00:00+00:00",
                     "forecast_time": "2026-12-19T20:30:00+00:00"})
    aurora.set_conditions({
        "location": "Test", "cloud_cover_percent": 45,
        "solar_elevation_degrees": -12.5, "darkness": "Астрономические сумерки",
        "forecast_time": "2026-12-19T20:00:00+00:00",
        "retrieved_at": "2026-12-19T19:50:00+00:00",
        "latitude": 51.0, "longitude": 2.0, "time_offset_minutes": 10,
    })
    aurora.set_conditions(None, "offline")
    aurora.grab()
    cme_page = CmePage()
    cme_page.set_events([], "нет сети")
    cme_page.set_lasco_images({}, "нет сети")
    cme_page.set_event_timeline([], "нет сети")
    cme_page.grab()


def test_chart_ignores_bad_timestamps_and_gaps(app):
    chart = SeriesChart("t")
    chart.set_points([("мусор", 1.0), ("2026-12-19 10:00:00", None),
                      ("2026-12-19 10:01:00", 2.0), ("2026-12-19 10:02:00", 3.0)])
    assert chart.point_count == 3
    chart.resize(400, 200)
    chart.grab()


def test_forecast_g_scale_maps_kp_9_minus_to_g4():
    assert _forecast_g_scale({"kp": 8.67}) == "G4"
    assert _forecast_g_scale({"kp": 9.0}) == "G5"


def test_main_window_shows_flare_links_and_notifies_once(app, tmp_path, monkeypatch):
    from datetime import datetime, timedelta

    from solar_wind.data.database import Database
    from solar_wind.ui import main_window as mw

    monkeypatch.setattr(mw.MainWindow, "refresh_data", lambda self: None)
    monkeypatch.setattr(mw.SolarPage, "refresh_image", lambda self, *args: None)  # без сети
    window = mw.MainWindow(Database(tmp_path / "t.sqlite3"))
    window.refresh_timer.stop()
    peak = (datetime.now(UTC) - timedelta(minutes=15)).strftime("%Y-%m-%dT%H:%MZ")
    snapshot = {
        "metrics": {}, "errors": {}, "fetched_at": None,
        "active_regions": [{
            "region": 3590, "observed_date": "2026-12-19", "area": 420,
            "number_spots": 18, "magnetic_class": "Beta-Gamma",
        }],
        "flare_events": [{
            "begin_time": peak, "max_time": peak, "end_time": peak, "max_class": "X1.2",
            "max_xrlong": 1.2e-4, "satellite": "19", "link_status": "matched",
            "region": 3590, "source_location": "N10E20", "cme_ids": ["C-CME-001"],
        }, {"begin_time": peak, "max_time": peak, "end_time": peak, "max_class": "C1.0",
            "max_xrlong": 1e-6, "satellite": "19", "link_status": "unavailable"}],
    }
    window._show_snapshot(snapshot)
    assert window.flare_table.columnCount() == 9
    assert window.flare_table.item(0, 6).text() == "AR 3590 · N10E20"
    assert window.flare_table.item(0, 7).text() == "C-CME-001"
    assert window.flare_table.item(0, 8).text() == (
        "SRS 2026-12-19 · площадь 420 · пятен 18 · магнитный класс Beta-Gamma"
    )
    assert window.flare_table.item(1, 6).text() == "DONKI недоступен"
    assert window.flare_table.item(1, 8).text() == "нет подтверждённой связи с DONKI"
    assert window.cme_page.timeline_table.rowCount() == 2
    assert "нет явной связи" in window.cme_page.timeline_table.item(0, 6).text() or "CME не связан" in window.cme_page.timeline_table.item(0, 6).text()
    assert len(window.alert_log) == 1
    window._show_snapshot(snapshot)
    assert len(window.alert_log) == 1  # повтор подавлен


def test_solar_page_exposes_hmi_magnetogram_controls(app, monkeypatch):
    from solar_wind.ui.solar_page import SolarPage

    monkeypatch.setattr(SolarPage, "refresh_image", lambda self, *args: None)
    page = SolarPage()
    assert page.hmi_refresh_button.text() == "Обновить магнитограмму"
    assert "HMI" in page.hmi_info.text()
    page.grab()


def test_aurora_page_edits_and_saves_observing_location(app, monkeypatch):
    from solar_wind.ui import aurora_page

    saved = {}

    def fake_save(location):
        normalized = {
            "name": location["name"].strip(),
            "latitude": float(location["latitude"]),
            "longitude": float(location["longitude"]),
        }
        saved.update(normalized)
        return normalized

    monkeypatch.setattr(aurora_page, "load_observing_location", lambda: {
        "name": "Gravelines, France", "latitude": 50.986, "longitude": 2.128,
    })
    monkeypatch.setattr(aurora_page, "save_observing_location", fake_save)
    page = AuroraPage()
    assert page.location_name.text() == "Gravelines, France"
    page.location_name.setText("Dunkerque, France")
    page.latitude.setText("51,034")
    page.longitude.setText("2,377")
    page.save_location_button.click()
    assert saved == {
        "name": "Dunkerque, France", "latitude": 51.034, "longitude": 2.377,
    }
    assert "Сохранено" in page.location_status.text()

def test_cme_impact_uses_archived_wind_and_magnetic_histories(app, tmp_path, monkeypatch):
    from datetime import datetime, timedelta

    from solar_wind.analysis.cme_impact import assess_cme_impacts as real_assess
    from solar_wind.data.database import Database
    from solar_wind.models.observation import DataKind, Observation
    from solar_wind.ui import main_window as mw

    monkeypatch.setattr(mw.MainWindow, "refresh_data", lambda self: None)
    monkeypatch.setattr(mw.SolarPage, "refresh_image", lambda self, *args: None)
    captured = {}

    def capture(cmes, **kwargs):
        captured.update(kwargs)
        return real_assess(cmes, **kwargs)

    monkeypatch.setattr(mw, "assess_cme_impacts", capture)
    database = Database(tmp_path / "impact.sqlite3")
    database.initialize()
    arrival = datetime.now(UTC) - timedelta(hours=2)
    received = datetime.now(UTC)
    observations = []
    series = {
        "wind_speed": ("км/с", [400, 410, 390, 520, 530, 510]),
        "density": ("см⁻³", [4, 5, 4, 8, 9, 8]),
        "bt": ("нТл", [6, 7, 6, 12, 13, 12]),
        "bz": ("нТл", [-2, -3, -2, -12, -13, -12]),
    }
    offsets = (-5, -4, -3, 0, 1, 2)
    for metric, (unit, values) in series.items():
        for offset, value in zip(offsets, values):
            observations.append(Observation(
                metric=metric, value=value, unit=unit,
                observed_at=arrival + timedelta(hours=offset),
                received_at=received, source="NOAA SWPC",
                kind=DataKind.OBSERVATION,
            ))
    database.save_observations(observations)
    window = mw.MainWindow(database)
    window.refresh_timer.stop()
    window._show_snapshot({
        "metrics": {}, "errors": {}, "fetched_at": None,
        "flare_events": [],
        "cme": [{
            "id": "CME-TEST", "earth_directed_model": True,
            "start_time": (arrival - timedelta(hours=20)).isoformat(),
            "forecast_arrival": arrival.isoformat(),
        }],
        "geomagnetic": {"dst_history": []},
        "kp_history": [],
    })
    assert len(captured["wind_history"]) == 6
    assert len(captured["mag_history"]) == 6
    assert window.cme_page.impact_status.text().find("скорость") >= 0
    window.close()



def test_solar_indices_page_accepts_empty_and_partial_data(app):
    from solar_wind.ui.solar_indices_page import SolarIndicesPage

    page = SolarIndicesPage()
    page.set_data({})
    page.set_data({
        "f107_history": [{"time_tag": "2026-12-19T00:00:00+00:00", "flux": 120.0}],
        "ap_history": [{"time_tag": "2026-12-19T12:00:00+00:00", "ap": 18, "status": "def"}],
        "symh_history": [{"time_tag": "2026-12-19T12:00:00+00:00", "symh": -45, "version_code": 1}],
    })
    assert "120.0" in page.f107_status.text()
    assert "18" in page.ap_status.text()
    assert "-45" in page.symh_status.text()
    page.grab()


def test_analytics_page_shows_monthly_observation_statistics(app, tmp_path):
    from datetime import datetime

    from solar_wind.data.database import Database
    from solar_wind.models.observation import Observation
    from solar_wind.ui.space_weather_pages import AnalyticsPage

    db = Database(tmp_path / "analytics.sqlite3")
    db.initialize()
    stamp = datetime(2026, 12, 1, tzinfo=UTC)
    db.save_observation(Observation("kp", 3.0, "", stamp, stamp, "NOAA"))
    page = AnalyticsPage(db)
    page.metric_selector.setCurrentIndex(page.metric_selector.findData("kp"))
    page.period.setCurrentIndex(page.period.findData(0))
    page.refresh()
    assert page.monthly_table.rowCount() == 1
    assert page.monthly_table.item(0, 0).text() == "2026-12"
    assert page.monthly_table.item(0, 1).text() == "1"
    assert "2026-12" in page.monthly_status.text()
    page.grab()


def test_historical_archive_page_shows_empty_archive_and_validates_range(app, tmp_path):
    from solar_wind.data.database import Database
    from solar_wind.ui.historical_archive_page import HistoricalArchivePage

    database = Database(tmp_path / "historical-ui.sqlite3")
    database.initialize()
    page = HistoricalArchivePage(database)
    assert page.table.rowCount() == 0
    assert page.start_year.value() == 2025
    assert page.end_year.value() == 2026
    page.start_year.setValue(2020)
    page.start_import()
    assert "от 1 до 24 месяцев" in page.status.text()
    assert page.start_button.isEnabled()
    page.grab()


def test_historical_archive_page_displays_per_index_errors_and_retries(app, tmp_path, monkeypatch):
    from solar_wind.data.database import Database
    from solar_wind.ui.historical_archive_page import HistoricalArchivePage

    database = Database(tmp_path / "historical-retry.sqlite3")
    database.initialize()
    database.save_historical_month_result(
        month="2026-11", metric="Ap", source="GFZ Potsdam Ap",
        summary=None, status="error", attempted_at="2026-12-19T20:00:00+00:00",
        error="temporary outage",
    )
    page = HistoricalArchivePage(database)
    assert page.table.rowCount() == 1
    assert page.table.item(0, 3).text() == "Ошибка"
    assert page.table.item(0, 9).text() == "temporary outage"
    assert page.retry_button.isEnabled()

    monkeypatch.setattr(
        "solar_wind.ui.historical_archive_page._ImportWorker",
        lambda db, months: type("Worker", (), {
            "progress": type("Signal", (), {"connect": lambda self, cb: None})(),
            "finished_result": type("Signal", (), {"connect": lambda self, cb: None})(),
            "start": lambda self: None,
            "isRunning": lambda self: False,
        })(),
    )
    page.retry_failed()
    assert page.start_button.isEnabled() is False
    assert page.cancel_button.isEnabled()


def test_historical_archive_page_renders_cycle_phase_comparison(app, tmp_path):
    from solar_wind.data.database import Database
    from solar_wind.ui.historical_archive_page import HistoricalArchivePage

    database = Database(tmp_path / "cycle-ui.sqlite3")
    database.initialize()
    database.save_historical_month_result(
        month="2019-12", metric="F10.7", source="GFZ Potsdam Fobs",
        summary={"count": 31, "minimum": 68.0, "average": 72.0, "maximum": 80.0},
        status="imported", attempted_at="2026-12-19T20:00:00+00:00",
    )
    page = HistoricalArchivePage(database)
    page.cycle_metric.setCurrentIndex(page.cycle_metric.findData("F10.7"))
    page.cycle_horizon.setCurrentIndex(page.cycle_horizon.findData(12))
    assert page.cycle_table.rowCount() == 48
    cycle25_row = next(
        row for row in range(page.cycle_table.rowCount())
        if page.cycle_table.item(row, 0).text() == "Цикл 25"
        and page.cycle_table.item(row, 1).text() == "0"
    )
    assert page.cycle_table.item(cycle25_row, 3).text() == "72"
    assert "заполнено 1 из 48" in page.cycle_status.text()
    assert page.cycle_coverage_table.rowCount() == 4
    cycle25_coverage = next(
        row for row in range(page.cycle_coverage_table.rowCount())
        if page.cycle_coverage_table.item(row, 0).text() == "Цикл 25"
    )
    assert page.cycle_coverage_table.item(cycle25_coverage, 1).text() == "1/12"
    assert page.cycle_coverage_table.item(cycle25_coverage, 2).text() == "11"
    assert page.cycle_coverage_table.item(cycle25_coverage, 3).text() == "8.3%"
    assert page.cycle_coverage_table.item(cycle25_coverage, 4).text() == "11"
    page.grab()



def test_historical_archive_cycle_selector_includes_smoothed_silso(app, tmp_path):
    from solar_wind.data.database import Database
    from solar_wind.ui.historical_archive_page import HistoricalArchivePage

    database = Database(tmp_path / "cycle-smoothed-ui.sqlite3")
    database.initialize()
    page = HistoricalArchivePage(database)
    index = page.cycle_metric.findData("Sunspot Number (13-month smoothed)")
    assert index >= 0
    page.cycle_metric.setCurrentIndex(index)
    page.cycle_horizon.setCurrentIndex(0)
    page.refresh_cycle_comparison()
    assert page.cycle_table.rowCount() == 48
    assert "заполнено 0 из 48" in page.cycle_status.text()
    page.grab()



def test_historical_archive_exports_cycle_comparison_csv(app, tmp_path, monkeypatch):
    from PySide6.QtWidgets import QFileDialog

    from solar_wind.data.database import Database
    from solar_wind.ui.historical_archive_page import HistoricalArchivePage

    database = Database(tmp_path / "cycle-export.sqlite3")
    database.initialize()
    database.save_historical_month_result(
        month="2019-12", metric="F10.7", source="GFZ Potsdam Fobs",
        summary={"count": 31, "minimum": 68.0, "average": 72.0, "maximum": 80.0},
        status="imported", attempted_at="2026-12-19T20:00:00+00:00",
    )
    destination = tmp_path / "solar-cycle.csv"
    monkeypatch.setattr(
        QFileDialog, "getSaveFileName",
        lambda *args, **kwargs: (str(destination), "CSV (*.csv)"),
    )
    page = HistoricalArchivePage(database)
    page.cycle_metric.setCurrentIndex(page.cycle_metric.findData("F10.7"))
    page.cycle_horizon.setCurrentIndex(page.cycle_horizon.findData(12))
    page.export_cycle_comparison()
    content = destination.read_text(encoding="utf-8-sig")
    assert "calendar_month_utc" in content
    assert "2019-12" in content
    assert "72.0" in content
    assert "missing" in content
    assert "Экспортировано 48 строк" in page.cycle_status.text()


def test_g_estimate_from_stale_kp_is_not_labelled_current(app):
    page = GeomagneticPage()
    page.set_data({"g_scale_estimate": 2,
                   "metrics": {"kp": {"observed_at": "2020-01-01T00:00:00+00:00"}}})
    assert "УСТАРЕЛО" in page.g_label.text()
    assert "не считать текущей" in page.g_label.text()
    page.set_data({"g_scale_estimate": 2, "metrics": {"kp": {}}})
    assert "не считать текущей" in page.g_label.text()


def test_g_estimate_from_fresh_kp_shows_age(app):
    from datetime import datetime

    stamp = datetime.now(UTC).isoformat()
    page = GeomagneticPage()
    page.set_data({"g_scale_estimate": 2, "metrics": {"kp": {"observed_at": stamp}}})
    assert "оценка по текущему Kp" in page.g_label.text()
    assert "УСТАРЕЛО" not in page.g_label.text()


def test_solar_wind_status_flags_stale_last_point(app):
    page = SolarWindPage()
    page.set_data({"wind_history": [{"time_tag": "2020-01-01 00:00:00", "speed": 400}],
                   "mag_history": []})
    assert "УСТАРЕЛО" in page.status.text()
    assert "возраст неизвестен" in page.status.text()


def test_aurora_page_shows_local_node_age_and_default_moscow(app, monkeypatch):
    from solar_wind.config import DEFAULT_OBSERVING_LOCATION
    from solar_wind.ui import aurora_page

    monkeypatch.setattr(
        aurora_page, "load_observing_location", lambda: dict(DEFAULT_OBSERVING_LOCATION)
    )
    page = AuroraPage()
    assert page.location_name.text() == "Москва, Россия"
    assert page.latitude.text() == "55.7558"
    assert page.longitude.text() == "37.6173"
    page.set_data({
        "observation_time": "2020-01-01T00:00:00+00:00",
        "forecast_time": "2020-01-01T00:30:00+00:00",
        "retrieved_at": "2020-01-01T00:05:00.123456+00:00",
        "northern_max_probability": 12.0, "northern_active_count": 3,
        "northern_points": [{"latitude": 65.0, "longitude": 10.0, "probability": 12.0}],
        "local_node": {"latitude": 56.0, "longitude": 38.0, "probability": 0.0, "distance_km": 42},
    })
    assert "УСТАРЕЛО" in page.status.text()
    assert "2020-01-01 00:05 UTC" in page.status.text()
    assert "0%" in page.local_node.text()
    assert "не вероятность увидеть" in page.local_node.text()
    page.set_data(None, "ошибка сети")
    assert page.local_node.text() == ""
