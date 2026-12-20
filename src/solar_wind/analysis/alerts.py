"""Правила уведомлений о событиях космической погоды.

Движок чистый (без Qt и сети): принимает снимок и текущее время, возвращает новые
события. Повторы подавляются по устойчивому ключу события; при первом запуске
учитываются только недавние события, чтобы не засыпать пользователя историей.
Каждое уведомление явно называет тип данных: измерение или прогноз модели.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from typing import Any

from solar_wind.analysis.geomagnetic import G_SCALE_TEXT, kp_to_g_scale
from solar_wind.data.persistence import parse_utc


@dataclass(frozen=True, slots=True)
class AlertThresholds:
    min_flare_flux: float = 5e-5          # M5.0 по GOES 0.1–0.8 нм, Вт/м²
    min_g_level: int = 1                  # по измеренному Kp
    bz_threshold: float = -10.0           # нТл
    bz_min_duration: timedelta = timedelta(minutes=30)
    bz_max_gap: timedelta = timedelta(minutes=10)   # разрыв в ряду разрывает серию
    bz_max_age: timedelta = timedelta(minutes=20)   # серия должна быть «живой»
    flare_max_age: timedelta = timedelta(hours=2)
    cme_max_age: timedelta = timedelta(hours=48)
    kp_max_age: timedelta = timedelta(hours=6)


@dataclass(frozen=True, slots=True)
class AlertEvent:
    key: str
    kind: str          # flare | geomagnetic | bz | cme
    title: str
    message: str
    data_kind: str     # "измерение" или "прогноз модели"
    event_time: datetime


@dataclass(slots=True)
class AlertEngine:
    thresholds: AlertThresholds = field(default_factory=AlertThresholds)
    seen: set[str] = field(default_factory=set)

    def evaluate(self, snapshot: dict[str, Any], now: datetime | None = None) -> list[AlertEvent]:
        now = now or datetime.now(UTC)
        found = [
            *self._flares(snapshot, now),
            *self._geomagnetic(snapshot, now),
            *self._bz(snapshot, now),
            *self._cme(snapshot, now),
        ]
        fresh = [event for event in found if event.key not in self.seen]
        self.seen.update(event.key for event in fresh)
        return sorted(fresh, key=lambda event: event.event_time)

    def _flares(self, snapshot, now):
        for event in snapshot.get("flare_events") or []:
            peak = parse_utc(event.get("max_time"))
            flux = event.get("max_xrlong")
            if peak is None or not isinstance(flux, (int, float)):
                continue
            if flux < self.thresholds.min_flare_flux or now - peak > self.thresholds.flare_max_age:
                continue
            region = event.get("region")
            where = f", область NOAA {region}" if type(region) is int and region > 0 else ""
            region_context = self._region_context(region, snapshot.get("active_regions") or [])
            message = (
                f"Пик {peak:%Y-%m-%d %H:%M} UTC, GOES-{event.get('satellite', '—')}{where}."
            )
            if region_context:
                message += " " + region_context
            yield AlertEvent(
                f"flare:{event.get('max_time')}", "flare",
                f"Солнечная вспышка {event.get('max_class', '—')}",
                message, "измерение", peak,
            )

    @staticmethod
    def _region_context(region, active_regions):
        """Возвращает только точное совпадение NOAA region number из текущего SRS."""
        if type(region) is not int or region <= 0 or not isinstance(active_regions, list):
            return ""
        match = next(
            (item for item in active_regions
             if isinstance(item, dict) and type(item.get("region")) is int
             and item["region"] == region),
            None,
        )
        if match is None:
            return ""
        details = []
        observed = match.get("observed_date")
        if isinstance(observed, str) and observed:
            details.append(f"SRS от {observed}")
        area = match.get("area")
        if (
            isinstance(area, (int, float))
            and not isinstance(area, bool)
            and math.isfinite(area)
            and area >= 0
        ):
            details.append(f"площадь {area:g}")
        spots = match.get("number_spots")
        if type(spots) is int and spots >= 0:
            details.append(f"пятен {spots}")
        magnetic = match.get("magnetic_class")
        if isinstance(magnetic, str) and magnetic.strip():
            details.append(f"магнитный класс {magnetic.strip()}")
        return "Активная область: " + ", ".join(details) + "." if details else ""

    def _geomagnetic(self, snapshot, now):
        metric = (snapshot.get("metrics") or {}).get("kp") or {}
        observed = parse_utc(metric.get("observed_at"))
        level = kp_to_g_scale(metric.get("value"))
        if observed is None or level is None or level < self.thresholds.min_g_level:
            return
        if now - observed > self.thresholds.kp_max_age:
            return
        yield AlertEvent(
            f"g:{level}:{observed.isoformat()}", "geomagnetic",
            f"Геомагнитная активность: {G_SCALE_TEXT[level]}",
            f"Измеренный Kp = {metric['value']:.2f} ({observed:%Y-%m-%d %H:%M} UTC). "
            "Класс G — оценка по Kp, не медицинский вывод.",
            "измерение", observed,
        )

    def _bz(self, snapshot, now):
        t = self.thresholds
        points = []
        for row in snapshot.get("mag_history") or []:
            stamp, bz = parse_utc(row.get("time_tag")), row.get("bz")
            if stamp is not None:
                points.append((stamp, bz if isinstance(bz, (int, float)) else None))
        points.sort(key=lambda item: item[0])
        if not points or now - points[-1][0] > t.bz_max_age:
            return
        start = None
        for stamp, bz in reversed(points):  # серия, заканчивающаяся последней точкой
            if bz is None or bz > t.bz_threshold:
                break
            if start is not None and start - stamp > t.bz_max_gap:
                break
            start = stamp
        if start is None:
            return
        newest = points[-1][0]
        if newest - start >= t.bz_min_duration:
            minutes = int((newest - start).total_seconds() // 60)
            yield AlertEvent(
                f"bz:{start.isoformat()}", "bz",
                "Устойчивый южный Bz",
                f"Bz ≤ {t.bz_threshold:g} нТл около {minutes} мин (с {start:%H:%M} UTC) — "
                "условия, благоприятные для геомагнитной бури.",
                "измерение", newest,
            )

    def _cme(self, snapshot, now):
        for event in snapshot.get("cme") or []:
            start = parse_utc(event.get("start_time"))
            if start is None or not event.get("earth_directed_model"):
                continue
            if now - start > self.thresholds.cme_max_age:
                continue
            arrival = event.get("forecast_arrival") or "время не указано"
            speed = event.get("speed")
            speed_text = f", скорость {speed:.0f} км/с" if isinstance(speed, (int, float)) else ""
            yield AlertEvent(
                f"cme:{event.get('id')}", "cme",
                "CME: модель Enlil направляет выброс к Земле",
                f"Выброс от {start:%Y-%m-%d %H:%M} UTC{speed_text}. Прогноз прибытия "
                f"(модель, не наблюдение): {arrival}.",
                "прогноз модели", start,
            )
