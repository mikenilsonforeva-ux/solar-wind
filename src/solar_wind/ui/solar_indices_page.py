"""Вкладка ежедневных солнечных и геомагнитных индексов."""

from __future__ import annotations

from PySide6.QtWidgets import QLabel, QVBoxLayout, QWidget

from solar_wind.analysis.freshness import DAILY_INDEX_STALE_AFTER_SECONDS, describe_age
from solar_wind.ui.charts import SeriesChart


def _age(rows: list) -> str:
    stamp = rows[-1].get("time_tag") if rows else None
    return describe_age(stamp, DAILY_INDEX_STALE_AFTER_SECONDS, assume_utc=True)


class SolarIndicesPage(QWidget):
    def __init__(self) -> None:
        super().__init__()
        layout = QVBoxLayout(self)
        title = QLabel("Солнечные и геомагнитные индексы")
        title.setObjectName("pageTitle")
        layout.addWidget(title)
        self.f107_status = QLabel("F10.7: ожидание данных NOAA SWPC")
        self.ap_status = QLabel("Ap: ожидание данных GFZ Potsdam")
        self.symh_status = QLabel("SYM-H: ожидание данных WDC Kyoto")
        for label in (self.f107_status, self.ap_status, self.symh_status):
            label.setObjectName("flareLabel")
            layout.addWidget(label)
        self.f107_chart = SeriesChart("Поток радиоизлучения F10.7", "sfu", color="#e8a33d")
        self.ap_chart = SeriesChart("Суточный планетарный индекс Ap", color="#4da3e8",
                                    y_min=0, y_max=400)
        self.symh_chart = SeriesChart("SYM-H (1 минута)", "нТл", color="#6ebd83")
        for chart in (self.f107_chart, self.ap_chart, self.symh_chart):
            layout.addWidget(chart)
        note = QLabel(
            "F10.7 — ежедневный поток на 10,7 см (sfu); Ap — среднесуточный планетарный "
            "индекс; SYM-H — минутный индекс симметричного возмущения, близкий по смыслу "
            "к Dst, но с минутным разрешением. Источники и статусы обработки различаются."
        )
        note.setWordWrap(True)
        note.setObjectName("muted")
        layout.addWidget(note)

    def set_data(self, data: dict) -> None:
        f107 = data.get("f107_history") or []
        ap = data.get("ap_history") or []
        symh = data.get("symh_history") or []
        self.f107_chart.set_points([(p["time_tag"], p["flux"]) for p in f107
                                    if p.get("time_tag") and p.get("flux") is not None])
        self.ap_chart.set_points([(p["time_tag"], p["ap"]) for p in ap
                                  if p.get("time_tag") and p.get("ap") is not None])
        self.symh_chart.set_points([(p["time_tag"], p["symh"]) for p in symh
                                    if p.get("time_tag") and p.get("symh") is not None])
        self.f107_status.setText(
            f"F10.7: {f107[-1]['flux']:.1f} sfu · {f107[-1]['time_tag']} · {_age(f107)}"
            if f107 else "F10.7: нет данных NOAA SWPC"
        )
        self.ap_status.setText(
            f"Ap: {ap[-1]['ap']:.0f} · {ap[-1].get('status', 'статус неизвестен')} · {ap[-1]['time_tag']} · {_age(ap)}"
            if ap else "Ap: нет данных GFZ Potsdam"
        )
        self.symh_status.setText(
            f"SYM-H: {symh[-1]['symh']:.0f} нТл · {symh[-1]['time_tag']} · {_age(symh)}"
            if symh else "SYM-H: нет данных WDC Kyoto"
        )
        errors = data.get("errors") or {}
        if errors:
            self.f107_status.setToolTip("; ".join(f"{key}: {value}" for key, value in errors.items()))
