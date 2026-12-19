"""Просмотр фактически сохранённых ежедневных записей NOAA SRS."""
from __future__ import annotations

from PySide6.QtWidgets import (
    QComboBox, QHBoxLayout, QLabel, QPushButton, QTableWidget,
    QTableWidgetItem, QVBoxLayout, QWidget,
)

from solar_wind.data.database import Database


class SolarRegionHistoryPage(QWidget):
    def __init__(self, database: Database, parent=None) -> None:
        super().__init__(parent)
        self.database = database
        layout = QVBoxLayout(self)
        title = QLabel("История активных областей NOAA")
        title.setObjectName("pageTitle")
        layout.addWidget(title)
        note = QLabel(
            "Архивируются ежедневные записи Solar Region Summary. Дата — дата "
            "наблюдения из бюллетеня, время получения хранится отдельно. "
            "Отсутствие региона в отчёте не трактуется как его исчезновение; "
            "между датами значения не интерполируются."
        )
        note.setWordWrap(True)
        layout.addWidget(note)
        controls = QHBoxLayout()
        controls.addWidget(QLabel("Активная область:"))
        self.region_filter = QComboBox()
        self.region_filter.addItem("Все области", None)
        self.region_filter.currentIndexChanged.connect(self.refresh)
        controls.addWidget(self.region_filter)
        refresh_button = QPushButton("Обновить")
        refresh_button.clicked.connect(self.refresh)
        controls.addWidget(refresh_button)
        controls.addStretch()
        layout.addLayout(controls)
        self.status = QLabel("История пока не загружена.")
        layout.addWidget(self.status)
        self.table = QTableWidget(0, 9)
        self.table.setHorizontalHeaderLabels([
            "Дата наблюдения", "NOAA AR", "Положение", "Площадь (µHem)",
            "Пятна", "Класс пятен", "Магнитный класс", "Вероятность M", "Получено UTC",
        ])
        self.table.setAlternatingRowColors(True)
        self.table.setSortingEnabled(True)
        self.table.horizontalHeader().setStretchLastSection(True)
        layout.addWidget(self.table)
        self.refresh()

    def refresh(self) -> None:
        selected = self.region_filter.currentData()
        records = self.database.list_solar_region_history(
            region=selected, limit=5000,
        )
        current = self.region_filter.currentData()
        known = sorted({item["region"] for item in self.database.list_solar_region_history(limit=20000)})
        self.region_filter.blockSignals(True)
        self.region_filter.clear()
        self.region_filter.addItem("Все области", None)
        for number in known:
            self.region_filter.addItem(str(number), number)
        index = self.region_filter.findData(current)
        self.region_filter.setCurrentIndex(max(0, index))
        self.region_filter.blockSignals(False)
        self.table.setSortingEnabled(False)
        self.table.setRowCount(len(records))
        for row, item in enumerate(records):
            probability = item.get("m_flare_probability")
            values = (
                item.get("observed_date", "—"), item.get("region", "—"),
                item.get("location", "—"),
                self._number(item.get("area")), item.get("number_spots", "—"),
                item.get("spot_class", "—"), item.get("magnetic_class", "—"),
                self._number(probability, suffix="%"),
                item.get("retrieved_at", "—"),
            )
            for column, value in enumerate(values):
                self.table.setItem(row, column, QTableWidgetItem(str(value)))
        self.table.setSortingEnabled(True)
        self.status.setText(
            f"Записей: {len(records)} · областей в архиве: {len(known)}"
        )

    @staticmethod
    def _number(value, suffix: str = "") -> str:
        return f"{value:g}{suffix}" if isinstance(value, (int, float)) else "—"
