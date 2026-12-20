"""Пути и пользовательские настройки приложения."""
from __future__ import annotations

import json
import math
import os
from pathlib import Path

from platformdirs import user_data_path

APP_NAME = "Solar Wind"
DEFAULT_OBSERVING_LOCATION = {
    "name": "Gravelines, France",
    "latitude": 50.986,
    "longitude": 2.128,
}


def app_data_dir() -> Path:
    """Возвращает системный каталог пользовательских данных приложения."""
    return Path(user_data_path(APP_NAME, appauthor=False))


def validate_observing_location(location: dict) -> dict:
    """Проверяет и нормализует название и координаты места наблюдения."""
    if not isinstance(location, dict):
        raise ValueError("Настройки места наблюдения должны быть объектом")
    name = str(location.get("name", "")).strip()
    if not name or len(name) > 100:
        raise ValueError("Укажите название места (от 1 до 100 символов)")
    try:
        latitude = float(location["latitude"])
        longitude = float(location["longitude"])
    except (KeyError, TypeError, ValueError) as exc:
        raise ValueError("Широта и долгота должны быть числами") from exc
    if not math.isfinite(latitude) or not -90 <= latitude <= 90:
        raise ValueError("Широта должна быть в диапазоне от −90 до 90°")
    if not math.isfinite(longitude) or not -180 <= longitude <= 180:
        raise ValueError("Долгота должна быть в диапазоне от −180 до 180°")
    return {"name": name, "latitude": latitude, "longitude": longitude}


def load_observing_location() -> dict:
    """Загружает место наблюдения; повреждённый файл безопасно заменяется значением по умолчанию."""
    path = app_data_dir() / "observing-location.json"
    try:
        return validate_observing_location(json.loads(path.read_text(encoding="utf-8")))
    except (OSError, ValueError, json.JSONDecodeError):
        return dict(DEFAULT_OBSERVING_LOCATION)


def save_observing_location(location: dict) -> dict:
    """Атомарно сохраняет проверенное место наблюдения."""
    normalized = validate_observing_location(location)
    directory = app_data_dir()
    directory.mkdir(parents=True, exist_ok=True)
    path = directory / "observing-location.json"
    temporary = path.with_suffix(".json.tmp")
    temporary.write_text(
        json.dumps(normalized, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    os.replace(temporary, path)
    return normalized
