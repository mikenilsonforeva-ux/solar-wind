"""Фоновое получение данных, не блокирующее Qt-интерфейс."""

import logging

from PySide6.QtCore import QThread, Signal

from solar_wind.analysis.geomagnetic import kp_to_g_scale
from solar_wind.data.providers.donki import fetch_cme
from solar_wind.data.providers.geomagnetic import fetch_geomagnetic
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

            # Независимые продукты не должны обнулять основную сводку при сбое.
            try:
                regions = latest_active_regions(fetch_active_regions())
                snapshot["active_regions"] = [region.as_dict() for region in regions]
                snapshot["active_regions_error"] = None
            except Exception as exc:  # noqa: BLE001
                logger.exception("Не удалось получить активные области NOAA")
                snapshot["active_regions"] = []
                snapshot["active_regions_error"] = str(exc)

            try:
                snapshot["geomagnetic"] = fetch_geomagnetic()
            except Exception as exc:  # noqa: BLE001
                logger.exception("Не удалось получить дополнительные геомагнитные продукты")
                snapshot["geomagnetic"] = {"errors": {"all": str(exc)}}

            kp = snapshot.get("metrics", {}).get("kp", {}).get("value")
            snapshot["g_scale_estimate"] = kp_to_g_scale(kp)

            try:
                snapshot["cme"] = fetch_cme()
                snapshot["cme_error"] = None
            except Exception as exc:  # noqa: BLE001
                logger.exception("Не удалось получить каталог CME NASA DONKI")
                snapshot["cme"] = []
                snapshot["cme_error"] = str(exc)

            self.completed.emit(snapshot)
        except Exception as exc:  # noqa: BLE001 - передаём сбой в UI
            logger.exception("Критическая ошибка фонового получения данных")
            self.failed.emit(f"{type(exc).__name__}: {exc}")
