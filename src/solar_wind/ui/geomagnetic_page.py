"""Вкладка «Геомагнетизм»: Kp, Dst, шкала G и предупреждения NOAA."""

from __future__ import annotations

from PySide6.QtWidgets import (
    QAbstractItemView,
    QHeaderView,
    QLabel,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from solar_wind.analysis.freshness import KP_STALE_AFTER_SECONDS, age_seconds, describe_age
from solar_wind.analysis.geomagnetic import G_SCALE_TEXT
from solar_wind.ui.charts import SeriesChart


class GeomagneticPage(QWidget):
    def __init__(self) -> None:
        super().__init__()
        layout = QVBoxLayout(self)
        title = QLabel("Геомагнитная обстановка")
        title.setObjectName("pageTitle")
        layout.addWidget(title)
        self.g_label = QLabel("Шкала NOAA G: ожидание данных…")
        self.g_label.setObjectName("flareLabel")
        layout.addWidget(self.g_label)
        self.kp_chart = SeriesChart("Планетарный Kp (измерения)", bars=True, y_min=0, y_max=9,
                                    thresholds=(5, 6, 7, 8))
        self.dst_chart = SeriesChart("Dst (Kyoto)", "нТл", color="#4da3e8", thresholds=(-50, -100))
        layout.addWidget(self.kp_chart)
        layout.addWidget(self.dst_chart)
        self.alerts_status = QLabel("Предупреждения NOAA SWPC")
        self.alerts_status.setObjectName("muted")
        layout.addWidget(self.alerts_status)
        self.alerts = QTableWidget(0, 3)
        self.alerts.setHorizontalHeaderLabels(["Выпущено (UTC)", "Продукт", "Заголовок"])
        self.alerts.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.alerts.verticalHeader().setVisible(False)
        self.alerts.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.ResizeToContents)
        self.alerts.horizontalHeader().setStretchLastSection(True)
        layout.addWidget(self.alerts, 1)
        note = QLabel("Kp и Dst — измерения. Шкала G по Kp — расчётная оценка; официальные "
                      "уровни R/S/G и прогнозы публикует NOAA SWPC.")
        note.setWordWrap(True)
        note.setObjectName("muted")
        layout.addWidget(note)

    def set_data(self, snapshot: dict) -> None:
        self.kp_chart.set_points([(r["time_tag"], r["kp"]) for r in snapshot.get("kp_history", [])
                                  if r.get("time_tag")][-96:])
        geo = snapshot.get("geomagnetic") or {}
        self.dst_chart.set_points([(r["time_tag"], r["dst"]) for r in geo.get("dst_history", [])][-168:])

        estimate = snapshot.get("g_scale_estimate")
        official = (geo.get("scales") or {}).get("current", {}).get("G")
        parts = []
        if official is not None:
            parts.append(f"официально (NOAA, сутки): {G_SCALE_TEXT.get(official, official)}")
        if estimate is not None:
            kp_stamp = ((snapshot.get("metrics") or {}).get("kp") or {}).get("observed_at")
            kp_age = describe_age(kp_stamp, KP_STALE_AFTER_SECONDS, assume_utc=True)
            level = G_SCALE_TEXT.get(estimate, estimate)
            seconds = age_seconds(kp_stamp, assume_utc=True)
            if seconds is None or seconds > KP_STALE_AFTER_SECONDS:
                parts.append(f"оценка по последнему Kp ({kp_age}): {level}; не считать текущей")
            else:
                parts.append(f"оценка по текущему Kp ({kp_age}): {level}")
        self.g_label.setText("Шкала G — " + "; ".join(parts) if parts else "Шкала G: нет данных")

        alerts = geo.get("alerts", [])
        self.alerts.setRowCount(len(alerts))
        for row, alert in enumerate(alerts):
            for col, key in enumerate(("issued", "product_id", "headline")):
                self.alerts.setItem(row, col, QTableWidgetItem(alert.get(key, "—")))
        errors = geo.get("errors") or {}
        self.alerts_status.setText(
            f"Предупреждений: {len(alerts)}" + (f" · недоступно: {', '.join(errors)}" if errors else "")
        )
