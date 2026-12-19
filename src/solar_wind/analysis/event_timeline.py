"""Построение временной шкалы вспышка → CME без недоказанных ассоциаций."""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from solar_wind.data.persistence import parse_utc
from solar_wind.analysis.event_linking import (
    AMBIGUOUS, MATCHED, UNAVAILABLE, STATUS_TEXT, UNMATCHED,
)


def build_event_timeline(
    flares: list[dict[str, Any]] | None,
    cmes: list[dict[str, Any]] | None,
) -> list[dict[str, Any]]:
    """Build rows using explicit DONKI links only; never infer a flare–CME link by time.

    A GOES-to-DONKI flare match is a separate, time/class-based association and is
    labeled as such. CME membership requires an explicit activityID cross-reference.
    """
    flares = flares or []
    cmes = cmes or []
    cmes_by_id = {str(event.get("id")): event for event in cmes if event.get("id")}
    linked_cme_ids: set[str] = set()
    rows: list[dict[str, Any]] = []

    for flare in flares:
        ids = sorted({str(value) for value in flare.get("cme_ids") or []})
        linked = [cmes_by_id[value] for value in ids if value in cmes_by_id]
        status = flare.get("link_status", UNAVAILABLE)
        flare_status = STATUS_TEXT.get(status, STATUS_TEXT[UNAVAILABLE])
        if linked:
            for cme in linked:
                linked_cme_ids.add(str(cme.get("id")))
                rows.append({
                    "time": flare.get("begin_time") or flare.get("max_time"),
                    "flare_peak": flare.get("max_time"),
                    "flare_class": flare.get("max_class") or "—",
                    "region": flare.get("region"),
                    "cme_time": cme.get("start_time"),
                    "cme_id": cme.get("id"),
                    "speed": cme.get("speed"),
                    "arrival": cme.get("forecast_arrival"),
                    "relation": "Явная связь CME в DONKI",
                    "flare_match": flare_status,
                    "kind": "linked",
                })
        else:
            rows.append({
                "time": flare.get("begin_time") or flare.get("max_time"),
                "flare_peak": flare.get("max_time"),
                "flare_class": flare.get("max_class") or "—",
                "region": flare.get("region"),
                "cme_time": None,
                "cme_id": None,
                "speed": None,
                "arrival": None,
                "relation": "CME не связан в каталоге",
                "flare_match": flare_status,
                "kind": "flare",
            })

    for cme in cmes:
        cme_id = str(cme.get("id") or "")
        if cme_id and cme_id in linked_cme_ids:
            continue
        rows.append({
            "time": cme.get("start_time"),
            "flare_peak": None,
            "flare_class": "—",
            "region": cme.get("region"),
            "cme_time": cme.get("start_time"),
            "cme_id": cme.get("id"),
            "speed": cme.get("speed"),
            "arrival": cme.get("forecast_arrival"),
            "relation": "Отдельное событие CME",
            "flare_match": "нет явной связи со вспышкой",
            "kind": "cme",
        })

    return sorted(
        rows,
        key=lambda row: (parse_utc(row.get("time")) or parse_utc(row.get("cme_time"))
            or parse_utc(row.get("flare_peak")) or datetime.min.replace(tzinfo=timezone.utc)),
        reverse=True,
    )
