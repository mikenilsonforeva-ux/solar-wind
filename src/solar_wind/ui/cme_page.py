"""Вкладка «CME»: корональные выбросы массы из NASA DONKI за 7 суток."""

from __future__ import annotations

from PySide6.QtWidgets import (
    QAbstractItemView, QHeaderView, QLabel, QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget,
)

COLUMNS = ("Начало (UTC)", "Источник", "Область AR", "Скорость, км/с", "Тип",
           "Полуугол, °", "Прогноз прибытия (модель)")


class CmePage(QWidget):
    def __init__(self) -> None:
        super().__init__()
        layout = QVBoxLayout(self)
        title = QLabel("Корональные выбросы массы · NASA DONKI · 7 суток")
        title.setObjectName("pageTitle")
        layout.addWidget(title)
        self.status = QLabel("Ожидание данных DONKI…")
        self.status.setObjectName("muted")
        layout.addWidget(self.status)
        self.table = QTableWidget(0, len(COLUMNS))
        self.table.setHorizontalHeaderLabels(list(COLUMNS))
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.setAlternatingRowColors(True)
        self.table.verticalHeader().setVisible(False)
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.ResizeToContents)
        self.table.horizontalHeader().setStretchLastSection(True)
        layout.addWidget(self.table, 1)
        note = QLabel("Параметры — результат анализа NASA CCMC; время прибытия — прогноз модели "
                      "Enlil, а не наблюдение. Без NASA_API_KEY используется DEMO_KEY с лимитами.")
        note.setWordWrap(True)
        note.setObjectName("muted")
        layout.addWidget(note)

    def set_events(self, events: list[dict], error: str | None) -> None:
        self.table.setRowCount(len(events))
        for row, event in enumerate(events):
            values = (
                event["start_time"].replace("T", " ").replace("Z", ""),
                event.get("source_location", "—"),
                event["region"] if event.get("region") is not None else "—",
                f"{event['speed']:.0f}" if event.get("speed") is not None else "—",
                event.get("type", "—"),
                f"{event['half_angle']:.0f}" if event.get("half_angle") is not None else "—",
                (event["forecast_arrival"] or "—") if event.get("forecast_arrival") else "—",
            )
            for col, value in enumerate(values):
                self.table.setItem(row, col, QTableWidgetItem(str(value)))
        self.status.setText(f"Ошибка DONKI: {error}" if error else f"Событий: {len(events)}")
