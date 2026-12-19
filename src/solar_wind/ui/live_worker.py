"""Фоновое получение данных, не блокирующее Qt-интерфейс."""

from PySide6.QtCore import QThread, Signal

from solar_wind.data.providers.noaa import fetch_live_snapshot
from solar_wind.data.providers.solar_regions import (
    fetch_active_regions,
    latest_active_regions,
)


class LiveDataWorker(QThread):
    completed = Signal(object)
    failed = Signal(str)

    def run(self) -> None:
        try:
            snapshot = fetch_live_snapshot().as_dict()

            # Активные области — независимый продукт NOAA.
            # Их недоступность не должна обнулять оперативную сводку.
            try:
                regions = latest_active_regions(fetch_active_regions())
                snapshot["active_regions"] = [
                    region.as_dict() for region in regions
                ]
                snapshot["active_regions_error"] = None
            except Exception as exc:  # noqa: BLE001
                snapshot["active_regions"] = []
                snapshot["active_regions_error"] = str(exc)

            self.completed.emit(snapshot)
        except Exception as exc:  # noqa: BLE001 - передаём сбой в UI
            self.failed.emit(str(exc))
