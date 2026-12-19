"""Вкладка «Солнечный ветер»: 12-часовые ряды скорости, плотности, температуры, Bt и Bz."""

from __future__ import annotations

from PySide6.QtWidgets import QGridLayout, QLabel, QVBoxLayout, QWidget

from solar_wind.ui.charts import SeriesChart


class SolarWindPage(QWidget):
    def __init__(self) -> None:
        super().__init__()
        layout = QVBoxLayout(self)
        title = QLabel("Солнечный ветер и межпланетное поле · 12 часов")
        title.setObjectName("pageTitle")
        layout.addWidget(title)
        grid = QGridLayout()
        self.charts = {
            "speed": SeriesChart("Скорость", "км/с", color="#e8a33d"),
            "density": SeriesChart("Плотность протонов", "см⁻³", color="#4da3e8"),
            "temperature": SeriesChart("Температура протонов", "K", color="#d96b6b", log_scale=True),
            "bt": SeriesChart("Bt", "нТл", color="#8a7be8"),
            "bz": SeriesChart("Bz (GSM)", "нТл", color="#5cc08a", thresholds=(0, -10)),
        }
        for index, chart in enumerate(self.charts.values()):
            grid.addWidget(chart, index // 2, index % 2)
        layout.addLayout(grid, 1)
        self.status = QLabel("Ожидание данных NOAA SWPC…")
        self.status.setObjectName("muted")
        layout.addWidget(self.status)

    def set_data(self, snapshot: dict) -> None:
        wind = snapshot.get("wind_history", [])
        mag = snapshot.get("mag_history", [])
        for key in ("speed", "density", "temperature"):
            self.charts[key].set_points([(p["time_tag"], p.get(key)) for p in wind])
        for key in ("bt", "bz"):
            self.charts[key].set_points([(p["time_tag"], p.get(key)) for p in mag])
        errors = snapshot.get("errors", {})
        bad = [name for name in ("wind", "mag") if name in errors]
        self.status.setText(
            f"Точек: ветер {len(wind)}, поле {len(mag)} · основной спутник по данным NOAA"
            + (f" · недоступно: {', '.join(bad)}" if bad else "")
        )
