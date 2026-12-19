"""Пути и настройки приложения."""

from pathlib import Path

from platformdirs import user_data_path

APP_NAME = "Solar Wind"


def app_data_dir() -> Path:
    """Возвращает системный каталог пользовательских данных приложения."""
    return Path(user_data_path(APP_NAME, appauthor=False))
