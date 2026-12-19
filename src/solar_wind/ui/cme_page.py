"""Вкладка CME: каталог NASA DONKI и оперативные изображения SOHO/LASCO."""
from __future__ import annotations

from datetime import datetime
from PySide6.QtCore import Qt
from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import (
    QAbstractItemView, QHBoxLayout, QHeaderView, QLabel, QTableWidget,
    QTableWidgetItem, QVBoxLayout, QWidget,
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

        image_title = QLabel("Корона Солнца · SOHO/LASCO")
        image_title.setObjectName("pageTitle")
        layout.addWidget(image_title)
        image_row = QHBoxLayout()
        self.lasco_labels: dict[str, QLabel] = {}
        self.lasco_metadata: dict[str, QLabel] = {}
        for instrument in ("C2", "C3"):
            column = QVBoxLayout()
            heading = QLabel(f"LASCO {instrument}")
            heading.setAlignment(Qt.AlignmentFlag.AlignCenter)
            image = QLabel("Изображение ещё не загружено")
            image.setAlignment(Qt.AlignmentFlag.AlignCenter)
            image.setMinimumSize(300, 300)
            image.setMaximumSize(512, 512)
            image.setScaledContents(True)
            image.setStyleSheet("QLabel { background: #101318; color: #d7dce2; }")
            metadata = QLabel("Время файла: не сообщается")
            metadata.setObjectName("muted")
            metadata.setWordWrap(True)
            column.addWidget(heading)
            column.addWidget(image)
            column.addWidget(metadata)
            image_row.addLayout(column)
            self.lasco_labels[instrument] = image
            self.lasco_metadata[instrument] = metadata
        layout.addLayout(image_row)
        self.lasco_status = QLabel("Ожидание изображений SOHO/LASCO…")
        self.lasco_status.setObjectName("muted")
        layout.addWidget(self.lasco_status)

        note = QLabel(
            "Параметры CME — результат анализа NASA CCMC; время прибытия — прогноз модели "
            "Enlil, а не наблюдение. LASCO C2 показывает внутреннюю, C3 — более внешнюю корону. "
            "Оперативные JPEG — quick-look изображения с минимальной обработкой, не "
            "калиброванные научные данные. Время HTTP Last-Modified, если доступно, "
            "относится к файлу и не подменяет время наблюдения."
        )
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
                event.get("forecast_arrival") or "—",
            )
            for col, value in enumerate(values):
                self.table.setItem(row, col, QTableWidgetItem(str(value)))
        self.status.setText(f"Ошибка DONKI: {error}" if error else f"Событий: {len(events)}")

    def set_lasco_images(self, images: dict, error: str | None = None) -> None:
        loaded = []
        for instrument, item in images.items():
            if instrument not in self.lasco_labels:
                continue
            raw = item.get("image") if isinstance(item, dict) else None
            pixmap = QPixmap()
            if raw and pixmap.loadFromData(raw, "JPG"):
                self.lasco_labels[instrument].setPixmap(pixmap)
                modified = item.get("http_modified_at")
                if isinstance(modified, datetime):
                    modified = modified.isoformat()
                self.lasco_metadata[instrument].setText(
                    f"HTTP Last-Modified: {modified or 'не сообщается'}"
                )
                loaded.append(instrument)
        if error:
            suffix = f" · ошибка обновления: {error}"
        else:
            suffix = ""
        self.lasco_status.setText(
            f"Получены изображения: {', '.join(loaded)}" if loaded else
            "Нет доступных изображений LASCO"
        )
        if suffix:
            self.lasco_status.setText(self.lasco_status.text() + suffix)
