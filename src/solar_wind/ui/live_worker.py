"""Фоновое получение данных, не блокирующее Qt-интерфейс."""

import logging

from PySide6.QtCore import QThread, Signal

from solar_wind.analysis.geomagnetic import kp_to_g_scale
from solar_wind.data.database import Database
from solar_wind.data.persistence import persist_snapshot
from solar_wind.data.providers.donki import fetch_cme
from solar_wind.data.providers.geomagnetic import fetch_geomagnetic
from solar_wind.data.providers.noaa import fetch_live_snapshot
from solar_wind.data.providers.solar_regions import (
    fetch_active_regions,
    latest_active_regions,
)

log = logging.getLogger(__name__)


class LiveDataWorker(QThread):
    completed = Signal(object)
    failed = Signal(str)

    def __init__(self, parent=None, database: Database | None = None) -> None:
        super().__init__(parent)
        self.database = database

    def run(self) -> None:
        try:
            snapshot = fetch_live_snapshot().as_dict()

            # Остальные продукты независимы: их недоступность не должна
            # обнулять оперативную сводку.
            try:
                regions = latest_active_regions(fetch_active_regions())
                snapshot["active_regions"] = [region.as_dict() for region in regions]
                snapshot["active_regions_error"] = None
            except Exception as exc:  # noqa: BLE001
                snapshot["active_regions"] = []
                snapshot["active_regions_error"] = str(exc)

            try:
                snapshot["geomagnetic"] = fetch_geomagnetic()
            except Exception as exc:  # noqa: BLE001
                snapshot["geomagnetic"] = {"errors": {"all": str(exc)}}
            kp = snapshot.get("metrics", {}).get("kp", {}).get("value")
            snapshot["g_scale_estimate"] = kp_to_g_scale(kp)

            try:
                snapshot["cme"] = fetch_cme()
                snapshot["cme_error"] = None
            except Exception as exc:  # noqa: BLE001
                snapshot["cme"] = []
                snapshot["cme_error"] = str(exc)

            if self.database is not None:
                try:
                    persist_snapshot(self.database, snapshot)
                except Exception:  # noqa: BLE001 - архив не должен ломать интерфейс
                    log.exception("Не удалось записать снимок в архив")

            self.completed.emit(snapshot)
        except Exception as exc:  # noqa: BLE001 - передаём сбой в UI
            self.failed.emit(str(exc))
