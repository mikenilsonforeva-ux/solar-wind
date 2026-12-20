"""Вкладка CME: каталог NASA DONKI и оперативные изображения SOHO/LASCO."""
from __future__ import annotations

from datetime import datetime

from PySide6.QtCore import Qt
from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import (
    QAbstractItemView,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

TIMELINE_COLUMNS = ("Вспышка", "Пик вспышки (UTC)", "Область", "CME (UTC)",
                    "Скорость, км/с", "Прибытие Enlil (UTC)", "Связь / качество сопоставления")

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

        timeline_title = QLabel("Цепочка событий · вспышка → CME → прогноз прибытия")
        timeline_title.setObjectName("pageTitle")
        layout.addWidget(timeline_title)
        self.timeline_table = QTableWidget(0, len(TIMELINE_COLUMNS))
        self.timeline_table.setHorizontalHeaderLabels(list(TIMELINE_COLUMNS))
        self.timeline_table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.timeline_table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.timeline_table.setAlternatingRowColors(True)
        self.timeline_table.verticalHeader().setVisible(False)
        self.timeline_table.horizontalHeader().setSectionResizeMode(
            QHeaderView.ResizeMode.ResizeToContents
        )
        self.timeline_table.horizontalHeader().setStretchLastSection(True)
        self.timeline_table.setMaximumHeight(230)
        layout.addWidget(self.timeline_table)
        self.timeline_status = QLabel("Ожидание связей GOES / NASA DONKI…")
        self.timeline_status.setObjectName("muted")
        layout.addWidget(self.timeline_status)
        self.impact_status = QLabel("Оценка фактического воздействия CME появится при наличии измерений до и после прогнозного прибытия.")
        self.impact_status.setObjectName("muted")
        self.impact_status.setWordWrap(True)
        layout.addWidget(self.impact_status)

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
        if error and events:
            self.status.setText(f"Показан последний кэш DONKI · {error} · событий: {len(events)}")
        elif error:
            self.status.setText(f"Ошибка DONKI: {error}")
        else:
            self.status.setText(f"Событий: {len(events)}")


    @staticmethod
    def _utc_text(value) -> str:
        if not value:
            return "—"
        return str(value).replace("T", " ").replace("Z", "").replace("+00:00", "")

    def set_event_timeline(self, rows: list[dict], error: str | None = None) -> None:
        self.timeline_table.setRowCount(len(rows))
        for row_index, event in enumerate(rows):
            speed = event.get("speed")
            values = (
                event.get("flare_class") or "—",
                self._utc_text(event.get("flare_peak")),
                str(event.get("region") or "—"),
                self._utc_text(event.get("cme_time")),
                f"{speed:.0f}" if isinstance(speed, (int, float)) else "—",
                self._utc_text(event.get("arrival")),
                f"{event.get('relation', '—')} · {event.get('flare_match', '—')}",
            )
            for column, value in enumerate(values):
                self.timeline_table.setItem(row_index, column, QTableWidgetItem(str(value)))
        if error and rows:
            self.timeline_status.setText(f"Временная шкала по последнему кэшу DONKI · {error}")
        elif error:
            self.timeline_status.setText(f"Ошибка построения временной шкалы: {error}")
        elif rows:
            linked = sum(1 for row in rows if row.get("kind") == "linked")
            self.timeline_status.setText(
                f"Записей: {len(rows)} · явных связей вспышка–CME: {linked}. "
                "Совпадение GOES–DONKI по времени/классу не является доказательством причинности."
            )
        else:
            self.timeline_status.setText("Нет событий для временной шкалы.")


    def set_impact_assessment(self, assessments: list[dict]) -> None:
        if not assessments:
            self.impact_status.setText("Нет CME с прогнозом прибытия для сопоставления.")
            return
        labels = {
            "arrival_pending": "ожидается прибытие по Enlil",
            "not_marked_earth_directed_by_enlil": "Enlil не отметил направление на Землю",
            "no_earth_arrival_estimate": "нет прогноза прибытия к Земле",
            "outside_recent_wind_history": "прибытие вне доступного 12-часового ряда ветра",
            "insufficient_history": "недостаточно измерений до/после",
        }
        lines = []
        for item in assessments[:5]:
            status = item.get("status")
            if status == "comparison_available":
                changes = []
                for key, title, unit in (
                    ("speed_km_s", "скорость", "км/с"),
                    ("bz_gsm_nt", "Bz", "нТл"),
                    ("kp", "Kp", ""),
                    ("dst_nt", "Dst", "нТл"),
                ):
                    value = (item.get("comparisons") or {}).get(key)
                    if value is not None:
                        changes.append(f"{title} {value['before']:.1f}→{value['after']:.1f}{(' ' + unit) if unit else ''}")
                detail = "; ".join(changes) if changes else "недостаточно рядов для сравнения"
                lines.append(f"{item.get('cme_id', 'CME')}: {detail}")
            else:
                lines.append(f"{item.get('cme_id', 'CME')}: {labels.get(status, 'нет оценки')}")
        self.impact_status.setText(
            "Измерения NOAA вокруг прогнозного прибытия (медианы за 6 ч до/после): "
            + " · ".join(lines)
            + ". Это временное сопоставление, а не доказательство причинной связи CME с изменениями."
        )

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
