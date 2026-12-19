"""Фоновое получение данных, не блокирующее Qt-интерфейс."""

import logging

from PySide6.QtCore import QThread, Signal

from solar_wind.data.providers.noaa import fetch_live_snapshot
from solar_wind.data.providers.solar_regions import (
    fetch_active_regions,
    latest_active_regions,
)


logger = logging.getLogger(__name__)


class LiveDataWorker(QThread):
    completed = Signal(object)
    failed = Signal(str)

    def run(self) -> None:
        try:
            snapshot = fetch_live_snapshot().as_dict()
            for source, message in snapshot.get("errors", {}).items():
                logger.warning("Ошибка получения продукта NOAA %s: %s", source, message)

            # Активные области — независимый продукт NOAA.
            # Их недоступность не должна обнулять оперативную сводку.
            try:
                regions = latest_active_regions(fetch_active_regions())
                snapshot["active_regions"] = [
                    region.as_dict() for region in regions
                ]
                snapshot["active_regions_error"] = None
            except Exception as exc:  # noqa: BLE001
                logger.exception("Не удалось получить активные области NOAA")
                snapshot["active_regions"] = []
                snapshot["active_regions_error"] = str(exc)

            self.completed.emit(snapshot)
        except Exception as exc:  # noqa: BLE001 - передаём сбой в UI
            logger.exception("Критическая ошибка фонового получения данных")
            self.failed.emit(f"{type(exc).__name__}: {exc}")
