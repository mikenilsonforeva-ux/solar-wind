"""Pure helpers for displaying live and archived metric values."""


def metric_for_display(metric: dict, archived_row: dict | None = None) -> dict:
    """Use the archived value only when the live endpoint has no value."""
    result = dict(metric or {})
    if result.get("value") is not None or not archived_row or archived_row.get("value") is None:
        return result
    result.update({
        "value": archived_row["value"],
        "observed_at": archived_row.get("observed_at"),
        "source": f"Локальный архив · {archived_row.get('source') or 'NOAA SWPC'}",
        "unit": archived_row.get("unit") or result.get("unit") or "",
    })
    return result
