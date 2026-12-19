"""Прозрачная связь вспышек GOES с каталогом вспышек и CME NASA DONKI.

Совпадение определяется только по времени пика (допуск) и букве класса. Если подходящих
кандидатов несколько или одна запись DONKI подходит нескольким вспышкам GOES, связь
считается неоднозначной и область не присваивается: вывод «не знаем» честнее догадки.
"""

from __future__ import annotations

from datetime import timedelta
from typing import Any

from solar_wind.data.persistence import parse_utc

MATCHED = "matched"
AMBIGUOUS = "ambiguous"
UNMATCHED = "unmatched"
UNAVAILABLE = "unavailable"   # каталог DONKI не получен

STATUS_TEXT = {
    MATCHED: "совпадение по времени и классу",
    AMBIGUOUS: "неоднозначно",
    UNMATCHED: "нет записи DONKI",
    UNAVAILABLE: "DONKI недоступен",
}


def _letter(value: Any) -> str:
    return value.strip()[:1].upper() if isinstance(value, str) and value.strip() else ""


def link_flares(goes_events: list[dict[str, Any]], donki_flares: list[dict[str, Any]] | None,
                cme_events: list[dict[str, Any]] | None = None,
                tolerance: timedelta = timedelta(minutes=10)) -> list[dict[str, Any]]:
    """Возвращает копии событий GOES с полями region, source_location, donki_flr_id,
    cme_ids и link_status. Исходные данные не изменяются."""
    if donki_flares is None:
        return [{**event, "region": None, "source_location": None, "donki_flr_id": None,
                 "cme_ids": [], "link_status": UNAVAILABLE} for event in goes_events]

    candidates: dict[int, list[int]] = {}
    claimed: dict[int, list[int]] = {}
    for g_index, goes in enumerate(goes_events):
        peak = parse_utc(goes.get("max_time"))
        letter = _letter(goes.get("max_class"))
        found = []
        for d_index, flare in enumerate(donki_flares):
            d_peak = parse_utc(flare.get("peak_time"))
            if peak is None or d_peak is None or abs(d_peak - peak) > tolerance:
                continue
            if letter and _letter(flare.get("class_type")) != letter:
                continue
            found.append(d_index)
            claimed.setdefault(d_index, []).append(g_index)
        candidates[g_index] = found

    result = []
    for g_index, goes in enumerate(goes_events):
        found = candidates[g_index]
        linked = {**goes, "region": None, "source_location": None, "donki_flr_id": None,
                  "cme_ids": [], "link_status": UNMATCHED}
        if len(found) == 1 and len(claimed[found[0]]) == 1:
            flare = donki_flares[found[0]]
            linked.update(
                region=flare.get("region"), source_location=flare.get("source_location"),
                donki_flr_id=flare.get("id"), link_status=MATCHED,
                cme_ids=_linked_cmes(flare, cme_events or []),
            )
        elif found:
            linked["link_status"] = AMBIGUOUS
        result.append(linked)
    return result


def _linked_cmes(flare: dict[str, Any], cme_events: list[dict[str, Any]]) -> list[str]:
    ids = {link for link in flare.get("linked_events") or [] if "-CME-" in link}
    flare_id = flare.get("id")
    for cme in cme_events:
        if flare_id and flare_id in (cme.get("linked_events") or []) and cme.get("id"):
            ids.add(cme["id"])
    return sorted(ids)
