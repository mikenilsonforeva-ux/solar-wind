
import pytest

from solar_wind import config


def test_location_settings_round_trip_and_atomic_path(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "app_data_dir", lambda: tmp_path)
    saved = config.save_observing_location({
        "name": "Dunkerque, France", "latitude": "51.034", "longitude": "2.377",
    })
    assert saved == {
        "name": "Dunkerque, France", "latitude": 51.034, "longitude": 2.377,
    }
    assert config.load_observing_location() == saved
    assert not (tmp_path / "observing-location.json.tmp").exists()


def test_missing_or_corrupt_location_uses_default(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "app_data_dir", lambda: tmp_path)
    assert config.load_observing_location() == config.DEFAULT_OBSERVING_LOCATION
    (tmp_path / "observing-location.json").write_text("{broken", encoding="utf-8")
    assert config.load_observing_location() == config.DEFAULT_OBSERVING_LOCATION


@pytest.mark.parametrize(
    "location",
    [
        {"name": "", "latitude": 50, "longitude": 2},
        {"name": "x" * 101, "latitude": 50, "longitude": 2},
        {"name": "Bad", "latitude": 91, "longitude": 2},
        {"name": "Bad", "latitude": 50, "longitude": 181},
        {"name": "Bad", "latitude": float("nan"), "longitude": 2},
        {"name": "Bad", "latitude": "north", "longitude": 2},
    ],
)
def test_invalid_location_is_rejected(location):
    with pytest.raises(ValueError):
        config.validate_observing_location(location)


def test_save_does_not_replace_existing_value_on_invalid_input(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "app_data_dir", lambda: tmp_path)
    original = config.save_observing_location(config.DEFAULT_OBSERVING_LOCATION)
    with pytest.raises(ValueError):
        config.save_observing_location({"name": "Bad", "latitude": 999, "longitude": 0})
    assert config.load_observing_location() == original


def test_default_observing_location_is_moscow():
    assert config.DEFAULT_OBSERVING_LOCATION == {
        "name": "Москва, Россия", "latitude": 55.7558, "longitude": 37.6173,
    }
    assert config.validate_observing_location(config.DEFAULT_OBSERVING_LOCATION)["name"]
