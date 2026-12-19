"""Интерфейс многомесячного импорта исторических индексов."""
from __future__ import annotations

from threading import Event

from PySide6.QtCore import QThread, Signal
from PySide6.QtWidgets import (
    QComboBox, QHBoxLayout, QLabel, QPushButton, QSpinBox, QTableWidget,
    QTableWidgetItem, QVBoxLayout, QWidget,
)

from solar_wind.data.database import Database
from solar_wind.data.historical_archive import HistoricalIndexArchive

_INDEX_INFO = {
    "F10.7": "GFZ Potsdam Fobs",
    "Ap": "GFZ Potsdam Ap",
    "SYM-H": "WDC Kyoto SYM-H",
}
_STATUS_TEXT = {"imported": "Импортирован", "empty": "Нет данных", "error": "Ошибка"}


class _ImportWorker(QThread):
    progress = Signal(str, int, int)
    finished_result = Signal(str)

    def __init__(self, database: Database, months: list[tuple[int, int]]) -> None:
        super().__init__()
        self.database = database
        self.months = months
        self.cancel_event = Event()

    def cancel(self) -> None:
        self.cancel_event.set()

    def run(self) -> None:
        archive = HistoricalIndexArchive(self.database)
        total = len(self.months)
        done = 0
        errors = 0
        for year, month in self.months:
            if self.cancel_event.is_set():
                self.finished_result.emit(
                    f"Импорт остановлен после {done} из {total} месяцев."
                )
                return
            try:
                outcomes = archive.import_month(year, month)
            except Exception as exc:
                self.finished_result.emit(
                    f"Ошибка {year:04d}-{month:02d}: {exc}"
                )
                return
            errors += sum(item["status"] == "error" for item in outcomes.values())
            done += 1
            self.progress.emit(f"{year:04d}-{month:02d}", done, total)
        self.finished_result.emit(
            f"Обработано месяцев: {done}. Ошибок по индексам: {errors}."
        )


class HistoricalArchivePage(QWidget):
    def __init__(self, database: Database, parent=None) -> None:
        super().__init__(parent)
        self.database = database
        self.worker: _ImportWorker | None = None

        layout = QVBoxLayout(self)
        title = QLabel("Исторический архив F10.7, Ap и SYM-H")
        title.setObjectName("pageTitle")
        layout.addWidget(title)
        note = QLabel(
            "Импорт выполняется в отдельном потоке последовательно по месяцам. "
            "Сводки и статусы каждого индекса сохраняются отдельно. Повторный "
            "запуск безопасен; остановка действует после текущего месячного запроса."
        )
        note.setWordWrap(True)
        layout.addWidget(note)

        controls = QHBoxLayout()
        self.start_year = QSpinBox()
        self.start_year.setRange(1932, 2100)
        self.start_year.setValue(2025)
        self.start_month = QComboBox()
        self.end_year = QSpinBox()
        self.end_year.setRange(1932, 2100)
        self.end_year.setValue(2026)
        self.end_month = QComboBox()
        for combo in (self.start_month, self.end_month):
            for month in range(1, 13):
                combo.addItem(f"{month:02d}", month)
        self.end_month.setCurrentIndex(11)
        for label, widget in (
            ("С:", self.start_year), ("", self.start_month),
            ("По:", self.end_year), ("", self.end_month),
        ):
            controls.addWidget(QLabel(label))
            controls.addWidget(widget)

        self.start_button = QPushButton("Начать импорт")
        self.start_button.clicked.connect(self.start_import)
        controls.addWidget(self.start_button)
        self.retry_button = QPushButton("Повторить ошибки")
        self.retry_button.clicked.connect(self.retry_failed)
        controls.addWidget(self.retry_button)
        self.cancel_button = QPushButton("Остановить")
        self.cancel_button.setEnabled(False)
        self.cancel_button.clicked.connect(self.cancel_import)
        controls.addWidget(self.cancel_button)
        refresh = QPushButton("Обновить архив")
        refresh.clicked.connect(self.refresh)
        controls.addWidget(refresh)
        controls.addStretch()
        layout.addLayout(controls)

        self.status = QLabel("Выберите период от 1 до 24 месяцев.")
        self.status.setWordWrap(True)
        layout.addWidget(self.status)

        self.table = QTableWidget(0, 10)
        self.table.setHorizontalHeaderLabels([
            "Месяц UTC", "Индекс", "Источник", "Статус", "Точек",
            "Минимум", "Среднее", "Максимум", "Последняя попытка UTC",
            "Последняя ошибка",
        ])
        self.table.setAlternatingRowColors(True)
        self.table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.table.horizontalHeader().setStretchLastSection(True)
        layout.addWidget(self.table, 1)
        self.refresh()

    def _start_worker(self, months: list[tuple[int, int]], label: str) -> None:
        if not months:
            self.status.setText("Нет месяцев для повторного импорта.")
            return
        self.worker = _ImportWorker(self.database, months)
        self.worker.progress.connect(self._progress)
        self.worker.finished_result.connect(self._finished)
        self.start_button.setEnabled(False)
        self.retry_button.setEnabled(False)
        self.cancel_button.setEnabled(True)
        self.status.setText(label)
        self.worker.start()

    def start_import(self) -> None:
        start = (self.start_year.value(), self.start_month.currentData())
        end = (self.end_year.value(), self.end_month.currentData())
        count = (end[0] * 12 + end[1]) - (start[0] * 12 + start[1]) + 1
        if count < 1 or count > 24:
            self.status.setText("Некорректный диапазон: выберите от 1 до 24 месяцев.")
            return
        months = []
        for offset in range(count):
            absolute = start[0] * 12 + start[1] - 1 + offset
            year, month0 = divmod(absolute, 12)
            months.append((year, month0 + 1))
        self._start_worker(months, "Подключение к историческим источникам…")

    def retry_failed(self) -> None:
        states = self.database.list_historical_import_state(status="error")
        month_keys = sorted({item["month"] for item in states})
        months = []
        for key in month_keys:
            year_text, month_text = key.split("-", 1)
            months.append((int(year_text), int(month_text)))
        self._start_worker(
            months, f"Повторный импорт месяцев с ошибками: {len(months)}…"
        )

    def cancel_import(self) -> None:
        if self.worker is not None:
            self.worker.cancel()
            self.cancel_button.setEnabled(False)
            self.status.setText("Остановка после текущего месячного запроса…")

    def _progress(self, month: str, done: int, total: int) -> None:
        self.status.setText(f"Обработано месяцев: {done}/{total} · последний: {month}")
        self.refresh()

    def _finished(self, message: str) -> None:
        self.start_button.setEnabled(True)
        self.cancel_button.setEnabled(False)
        self.status.setText(message)
        self.refresh()
        self.retry_button.setEnabled(
            bool(self.database.list_historical_import_state(status="error"))
        )

    def refresh(self) -> None:
        summaries = {
            (item["month"], item["metric"]): item
            for item in self.database.list_historical_months(limit=1200)
        }
        states = {
            (item["month"], item["metric"]): item
            for item in self.database.list_historical_import_state(limit=1200)
        }
        keys = sorted(set(summaries) | set(states))
        self.table.setRowCount(len(keys))
        for row, key in enumerate(keys):
            summary = summaries.get(key, {})
            state = states.get(key, {})
            metric = key[1]
            status = _STATUS_TEXT.get(state.get("status"), "—")
            values = (
                key[0], metric, summary.get("source", _INDEX_INFO.get(metric, "—")),
                status, summary.get("count", "—"),
                f'{summary["minimum"]:.4g}' if summary else "—",
                f'{summary["average"]:.4g}' if summary else "—",
                f'{summary["maximum"]:.4g}' if summary else "—",
                state.get("last_attempt_at", summary.get("retrieved_at", "—")),
                state.get("last_error") or "—",
            )
            for column, value in enumerate(values):
                self.table.setItem(row, column, QTableWidgetItem(str(value)))
        failed = self.database.list_historical_import_state(status="error")
        self.retry_button.setEnabled(bool(failed) and (
            self.worker is None or not self.worker.isRunning()
        ))

    def closeEvent(self, event) -> None:
        if self.worker is not None and self.worker.isRunning():
            self.worker.cancel()
            self.worker.wait(60_000)
        super().closeEvent(event)
