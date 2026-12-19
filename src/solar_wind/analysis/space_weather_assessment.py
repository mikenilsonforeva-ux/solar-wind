"""Правиловая оценка космической погоды по наблюдениям NOAA/GOES.

Не является медицинским прогнозом. Отсутствующие или устаревшие данные
не интерпретируются как спокойная обстановка.
"""
from __future__ import annotations

from datetime import datetime, timezone


def _value(metrics: dict, key: str) -> float | None:
    try:
        value = metrics.get(key, {}).get("value")
        return float(value) if value is not None else None
    except (TypeError, ValueError, AttributeError):
        return None


def _age_minutes(metric: dict, now: datetime) -> float | None:
    stamp = metric.get("observed_at")
    if not stamp:
        return None
    try:
        parsed = datetime.fromisoformat(str(stamp).replace("Z", "+00:00"))
        if parsed.tzinfo is None:
            parsed = parsed.replace(tzinfo=timezone.utc)
        return max(0.0, (now - parsed.astimezone(timezone.utc)).total_seconds() / 60)
    except ValueError:
        return None


def geomagnetic_level(kp: float | None) -> tuple[str, str]:
    if kp is None or not 0 <= kp <= 9:
        return "Нет оценки", "Индекс Kp отсутствует или некорректен."
    if kp < 5:
        return "G0 · без бури", "Геомагнитная буря по шкале NOAA не достигла уровня G1."
    level = min(5, int(kp))
    names = {
        1: "G1 · слабая", 2: "G2 · умеренная", 3: "G3 · сильная",
        4: "G4 · очень сильная", 5: "G5 · экстремальная",
    }
    descriptions = {
        1: "Возможны слабые колебания энергосистем и небольшие эффекты для спутников.",
        2: "Возможны напряжения в высокоширотных энергосистемах и ухудшение ВЧ-связи.",
        3: "Возможны перебои спутниковой навигации и радиосвязи, дополнительные эффекты для спутников.",
        4: "Возможны серьёзные нарушения навигации, радиосвязи и работы энергосистем.",
        5: "Возможны масштабные нарушения энергосистем, спутниковой навигации и радиосвязи.",
    }
    return names[level], descriptions[level]


def xray_level(flux: float | None) -> tuple[str, str]:
    if flux is None or flux <= 0:
        return "Нет оценки", "Нет измерения рентгеновского потока GOES."
    if flux >= 2e-3:
        return "R5 · экстремальное радиозатемнение (по порогу потока)", "Порог R5 NOAA: X20."
    if flux >= 1e-3:
        return "R4 · сильное радиозатемнение (по порогу потока)", "Порог R4 NOAA: X10."
    if flux >= 1e-4:
        return "R3 · сильное радиозатемнение (по порогу потока)", "Порог R3 NOAA: X1."
    if flux >= 5e-5:
        return "R2 · умеренное радиозатемнение (по порогу потока)", "Порог R2 NOAA: M5."
    if flux >= 1e-5:
        return "R1 · слабое радиозатемнение (по порогу потока)", "Порог R1 NOAA: M1."
    return "R0 · ниже порога R1", "Текущий поток ниже порога M1; это не классификация отдельной вспышки."


def assess_space_weather(snapshot: dict, *, now: datetime | None = None) -> dict[str, str]:
    now = (now or datetime.now(timezone.utc)).astimezone(timezone.utc)
    metrics = snapshot.get("metrics", {})
    kp_metric = metrics.get("kp", {})
    kp = _value(metrics, "kp")
    g_label, g_effect = geomagnetic_level(kp)
    age = _age_minutes(kp_metric, now)
    if age is None:
        freshness = "Kp: время измерения неизвестно; достоверность текущей оценки ограничена."
    elif age > 360:
        freshness = f"Kp устарел: {age / 60:.1f} ч. Не считать оценку текущей."
    elif age > 180:
        freshness = f"Kp получен {age:.0f} мин назад; показатель может не отражать текущую обстановку."
    else:
        freshness = f"Возраст измерения Kp: {age:.0f} мин."

    xray = _value(metrics, "xray")
    r_label, r_effect = xray_level(xray)
    bz = _value(metrics, "bz")
    bt = _value(metrics, "bt")
    wind = _value(metrics, "wind_speed")
    if bz is None or bt is None or wind is None:
        solar_wind = "Недостаточно данных солнечного ветра для оценки геоэффективности."
    elif bz <= -10 and bt >= 10 and wind >= 400:
        solar_wind = "Наблюдается сочетание сильного южного Bz, усиленного поля и быстрого потока; условия могут поддерживать геомагнитные возмущения."
    elif bz < 0:
        solar_wind = f"Bz южный ({bz:.1f} нТл); геоэффективность зависит от длительности и силы поля."
    else:
        solar_wind = f"По последнему измерению Bz ({bz:.1f} нТл) выраженный южный компонент не отмечен."

    events = snapshot.get("flare_events", [])
    recent = [event for event in events if str(event.get("max_class", "")).startswith(("M", "X"))]
    if recent:
        flare_summary = "Последние события M/X: " + ", ".join(
            f"{event.get('max_class')} ({event.get('max_time')})" for event in recent[:3]
        )
    else:
        flare_summary = "В переданном каталоге нет зарегистрированных вспышек классов M/X."

    # G-scale describes geomagnetic/technological impacts, not a medical severity scale.
    health = (
        "Для населения на поверхности Земли геомагнитный класс G сам по себе "
        "не означает доказанный серьёзный медицинский риск. Эта программа не "
        "диагностирует влияние на самочувствие и не даёт медицинских рекомендаций. "
        "Повышенное радиационное воздействие относится прежде всего к космонавтам "
        "и отдельным авиационным маршрутам на больших высотах и высоких широтах "
        "при солнечных радиационных бурях S1–S5; индекс S здесь пока не получен."
    )
    source = "Источники: NOAA SWPC Kp, GOES X-ray и каталог вспышек. " + freshness
    return {
        "geomagnetic": g_label,
        "geomagnetic_effect": g_effect,
        "solar_radiation": r_label,
        "solar_radiation_effect": r_effect,
        "solar_wind": solar_wind,
        "flares": flare_summary,
        "health": health,
        "source": source,
    }
