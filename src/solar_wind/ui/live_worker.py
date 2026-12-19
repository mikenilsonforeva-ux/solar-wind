"""Фоновое получение данных, не блокирующее Qt-интерфейс."""

from PySide6.QtCore import QThread, Signal

from solar_wind.data.providers.noaa import fetch_live_snapshot


class LiveDataWorker(QThread):
    completed = Signal(object)
    failed = Signal(str)

    def run(self) -> None:
        try:
            self.completed.emit(fetch_live_snapshot().as_dict())
        except Exception as exc:  # noqa: BLE001 - передаём сбой в UI
            self.failed.emit(str(exc))
