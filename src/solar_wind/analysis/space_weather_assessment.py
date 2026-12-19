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
    level = min(5, int(kp) - 4)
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


def solar_radiation_level(proton_flux: float | None) -> tuple[str, str]:
    """Шкала NOAA S по интегральному потоку протонов >10 MeV в pfu."""
    if proton_flux is None or proton_flux < 0:
        return "Нет оценки", "Нет измерения GOES протонного потока >10 MeV."
    if proton_flux >= 100000:
        return "S5 · экстремальная", "Порог NOAA S5: 100000 pfu."
    if proton_flux >= 10000:
        return "S4 · тяжёлая", "Порог NOAA S4: 10000 pfu."
    if proton_flux >= 1000:
        return "S3 · сильная", "Порог NOAA S3: 1000 pfu."
    if proton_flux >= 100:
        return "S2 · умеренная", "Порог NOAA S2: 100 pfu."
    if proton_flux >= 10:
        return "S1 · слабая", "Порог NOAA S1: 10 pfu."
    return "S0 · ниже порога S1", "Поток протонов >10 MeV ниже порога S1 (10 pfu)."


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
    if kp is not None and age is None:
        g_label = "Время неизвестно · " + g_label
    elif kp is not None and age > 180:
        g_label = "Устаревшие данные · " + g_label

    proton_age = _age_minutes(metrics.get("proton_flux", {}), now)
    if proton_age is None:
        proton_freshness = "Время измерения протонов неизвестно."
    elif proton_age > 180:
        proton_freshness = f"Протонный поток устарел ({proton_age:.0f} мин); уровень S не считать текущим."
    else:
        proton_freshness = f"Возраст измерения протонов: {proton_age:.0f} мин."

    xray = _value(metrics, "xray")
    r_label, r_effect = xray_level(xray)
    proton_flux = _value(metrics, "proton_flux")
    s_label, s_effect = solar_radiation_level(proton_flux)
    if proton_age is None:
        s_label = "Время неизвестно · " + s_label
    elif proton_age > 180:
        s_label = "Устаревшие данные · " + s_label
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

    regions = snapshot.get("active_regions", [])
    if isinstance(regions, list) and regions:
        classes = sorted({
            str(region.get("magnetic_class") or region.get("mag_class"))
            for region in regions
            if isinstance(region, dict)
            and (region.get("magnetic_class") or region.get("mag_class"))
            and str(region.get("magnetic_class") or region.get("mag_class")) != "—"
        })
        region_summary = f"В последнем отчёте NOAA: активных областей {len(regions)}."
        if classes:
            region_summary += " Магнитные классы: " + ", ".join(classes[:8]) + "."
    else:
        region_summary = "Данные об активных областях NOAA отсутствуют; число областей не оценено."

    events = snapshot.get("flare_events", [])
    recent = [event for event in events if str(event.get("max_class", "")).startswith(("M", "X"))]
    if recent:
        flare_summary = "Последние события M/X: " + ", ".join(
            f"{event.get('max_class')} ({event.get('max_time')})" for event in recent[:3]
        )
    else:
        flare_summary = "В переданном каталоге нет зарегистрированных вспышек классов M/X."

    # G-scale describes geomagnetic/technological impacts, not a medical severity scale.
    if proton_flux is None:
        health = (
            "Нет измерения протонного потока GOES, поэтому оценить солнечную "
            "радиационную бурю нельзя. Геомагнитный индекс G не является медицинской "
            "шкалой. Для населения на поверхности Земли он сам по себе не доказывает "
            "серьёзный медицинский риск."
        )
    elif proton_age is None or proton_age > 180:
        health = (
            f"Последнее доступное значение протонного потока соответствует {s_label}, "
            "но время измерения неизвестно или данные старше трёх часов. Нельзя "
            "считать этот уровень текущим или делать вывод о радиационной обстановке "
            "сейчас. При актуальных солнечных радиационных бурях внимание уделяется "
            "прежде всего космонавтам и авиации на больших высотах и высоких широтах."
        )
    elif proton_flux >= 10:
        health = (
            f"Зафиксирован уровень {s_label} по протонному потоку GOES >10 MeV. "
            "Такие события важны прежде всего для космонавтов и авиации на больших "
            "высотах и высоких широтах. Это не означает автоматически серьёзную "
            "опасность для людей на поверхности Земли. Программа не оценивает "
            "индивидуальное здоровье и не заменяет авиационные предупреждения."
        )
    else:
        health = (
            "По доступному измерению GOES протонный поток ниже порога S1. "
            "Геомагнитный индекс G не является медицинской шкалой; для населения "
            "на поверхности Земли он сам по себе не доказывает серьёзный "
            "медицинский риск. Программа не диагностирует самочувствие."
        )
    source = "Источники: NOAA SWPC Kp, GOES X-ray, GOES >10 MeV и каталог вспышек. " + freshness + " " + proton_freshness
    return {
        "geomagnetic": g_label,
        "geomagnetic_effect": g_effect,
        "solar_radiation": r_label,
        "solar_radiation_effect": r_effect,
        "particle_radiation": s_label,
        "particle_radiation_effect": s_effect,
        "solar_wind": solar_wind,
        "flares": flare_summary,
        "active_regions": region_summary,
        "health": health,
        "source": source,
    }
