"""Фоновое получение данных, не блокирующее Qt-интерфейс."""

import logging

from PySide6.QtCore import QThread, Signal

from solar_wind.analysis.geomagnetic import kp_to_g_scale
from solar_wind.analysis.event_linking import link_flares
from solar_wind.data.providers.donki import cache_status, fetch_cme, fetch_flr
from solar_wind.data.providers.lasco import fetch_lasco_images
from solar_wind.data.providers.aurora import fetch_ovation
from solar_wind.data.providers.aurora_conditions import fetch_local_conditions
from solar_wind.config import load_observing_location
from solar_wind.data.providers.geomagnetic import fetch_geomagnetic
from solar_wind.data.providers.noaa import fetch_live_snapshot
from solar_wind.data.providers.solar_indices import fetch_solar_indices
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

            try:
                snapshot["solar_indices"] = fetch_solar_indices()
            except Exception as exc:  # noqa: BLE001 - новые индексы независимы от основной сводки
                logger.exception("Не удалось получить дополнительные солнечные индексы")
                snapshot["solar_indices"] = {"errors": {"all": str(exc)}}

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
                status = cache_status("cme:7")
                snapshot["cme_error"] = (
                    f"кэш ({status['age_seconds'] / 60:.0f} мин); обновление не удалось: {status['error']}"
                    if status["stale"] else None
                )
            except Exception as exc:  # noqa: BLE001
                logger.exception("Не удалось получить каталог CME NASA DONKI")
                snapshot["cme"] = []
                snapshot["cme_error"] = str(exc)


            try:
                snapshot["aurora"] = fetch_ovation()
                snapshot["aurora_error"] = None
            except Exception as exc:  # noqa: BLE001 - прогноз сияния независим от остальных продуктов
                logger.exception("Не удалось получить прогноз сияния NOAA OVATION")
                snapshot["aurora"] = None
                snapshot["aurora_error"] = str(exc)

            try:
                forecast_time = (snapshot.get("aurora") or {}).get("forecast_time")
                location = load_observing_location()
                snapshot["aurora_conditions"] = fetch_local_conditions(
                    latitude=location["latitude"], longitude=location["longitude"],
                    location_name=location["name"], forecast_time=forecast_time,
                )
                snapshot["aurora_conditions_error"] = None
            except Exception as exc:  # noqa: BLE001 - местная погода не должна ломать NOAA
                logger.exception("Не удалось получить местные условия наблюдения сияния")
                snapshot["aurora_conditions"] = None
                snapshot["aurora_conditions_error"] = str(exc)

            # Quick-look изображения короны загружаются независимо от каталога CME.
            try:
                lasco = fetch_lasco_images()
                snapshot["lasco"] = {
                    name: {
                        "image": item.image,
                        "http_modified_at": item.http_modified_at,
                        "retrieved_at": item.retrieved_at,
                        "source_url": item.source_url,
                    }
                    for name, item in lasco.items()
                }
                snapshot["lasco_error"] = None
            except Exception as exc:  # noqa: BLE001 - LASCO не должен скрывать остальные данные
                logger.exception("Не удалось получить оперативные изображения SOHO/LASCO")
                snapshot["lasco"] = {}
                snapshot["lasco_error"] = str(exc)

            # Связь вспышек GOES с каталогом DONKI; сбой DONKI не скрывает сами вспышки.
            try:
                donki_flares = fetch_flr()
                status = cache_status("flr:7")
                snapshot["donki_flares_error"] = (
                    f"кэш ({status['age_seconds'] / 60:.0f} мин); обновление не удалось: {status['error']}"
                    if status["stale"] else None
                )
            except Exception as exc:  # noqa: BLE001
                logger.exception("Не удалось получить каталог вспышек NASA DONKI")
                donki_flares = None
                snapshot["donki_flares_error"] = str(exc)
            snapshot["flare_events"] = link_flares(
                snapshot.get("flare_events", []), donki_flares, snapshot.get("cme", [])
            )

            self.completed.emit(snapshot)
        except Exception as exc:  # noqa: BLE001 - передаём сбой в UI
            logger.exception("Критическая ошибка фонового получения данных")
            self.failed.emit(f"{type(exc).__name__}: {exc}")
