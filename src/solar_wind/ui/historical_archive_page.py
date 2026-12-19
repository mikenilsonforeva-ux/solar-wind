"""Интерфейс возобновляемого архива многолетних солнечных индексов."""

from __future__ import annotations

from datetime import datetime, timezone
from threading import Event

from PySide6.QtCore import QThread, Signal
from PySide6.QtWidgets import (
    QAbstractItemView, QHBoxLayout, QLabel, QPushButton, QScrollArea, QSpinBox, QTableWidget,
    QTableWidgetItem, QVBoxLayout, QWidget,
)

from solar_wind.data.database import Database
from solar_wind.data.historical_import import import_historical_range


METRIC_LABELS = {
    "f107": "F10.7 · GFZ Fobs",
    "ap": "Ap · GFZ",
    "symh": "SYM-H · WDC Kyoto",
}


class HistoricalImportWorker(QThread):
    progress = Signal(object)
    completed = Signal(object)

    def __init__(self, database: Database, start_year: int, end_year: int, parent=None):
        super().__init__(parent)
        self.database = database
        self.start_year = start_year
        self.end_year = end_year
        self._cancel = Event()

    def cancel(self) -> None:
        self._cancel.set()

    def run(self) -> None:
        result = import_historical_range(
            self.database, self.start_year, self.end_year,
            progress=self.progress.emit, is_cancelled=self._cancel.is_set,
        )
        self.completed.emit(result)


class HistoricalArchivePage(QScrollArea):
    """Импортирует месячные сводки в отдельную таблицу SQLite и показывает покрытие."""

    def __init__(self, database: Database, parent=None):
        super().__init__(parent)
        self.database = database
        self.worker: HistoricalImportWorker | None = None
        self.setWidgetResizable(True)
        content = QWidget()
        self.setWidget(content)
        layout = QVBoxLayout(content)

        title = QLabel("Многолетний архив солнечных индексов")
        title.setObjectName("pageTitle")
        layout.addWidget(title)
        intro = QLabel(
            "Загрузка выполняется последовательно, месяц за месяцем. После закрытия приложения "
            "можно повторить тот же диапазон: уже полученные месяцы будут пропущены, ошибки "
            "источников — повторно запрошены. F10.7 и Ap поступают как суточные данные, "
            "SYM-H агрегируется из минутных значений. Пропуски не заполняются."
        )
        intro.setWordWrap(True)
        layout.addWidget(intro)

        controls = QHBoxLayout()
        current_year = datetime.now(timezone.utc).year
        controls.addWidget(QLabel("С года:"))
        self.start_year = QSpinBox()
        self.start_year.setRange(1932, current_year)
        self.start_year.setValue(1981)
        controls.addWidget(self.start_year)
        controls.addWidget(QLabel("По год:"))
        self.end_year = QSpinBox()
        self.end_year.setRange(1932, current_year)
        self.end_year.setValue(current_year)
        controls.addWidget(self.end_year)
        self.import_button = QPushButton("Загрузить / продолжить")
        self.import_button.clicked.connect(self.start_import)
        controls.addWidget(self.import_button)
        self.cancel_button = QPushButton("Остановить после текущего месяца")
        self.cancel_button.setEnabled(False)
        self.cancel_button.clicked.connect(self.cancel_import)
        controls.addWidget(self.cancel_button)
        refresh_button = QPushButton("Обновить таблицу")
        refresh_button.clicked.connect(self.refresh)
        controls.addWidget(refresh_button)
        controls.addStretch()
        layout.addLayout(controls)

        self.status = QLabel("Архив ещё не загружен.")
        self.status.setWordWrap(True)
        self.status.setObjectName("muted")
        layout.addWidget(self.status)
        self.table = QTableWidget(0, 9)
        self.table.setHorizontalHeaderLabels([
            "Месяц UTC", "Показатель", "Точек", "Ожидаемо*", "Покрытие*",
            "Минимум", "Среднее", "Максимум", "Состояние / ошибка",
        ])
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.setAlternatingRowColors(True)
        self.table.setSortingEnabled(False)
        self.table.horizontalHeader().setStretchLastSection(True)
        layout.addWidget(self.table)
        note = QLabel(
            "* Ожидаемое число точек используется только как ориентир покрытия: "
            "исторические поставщики могут иметь собственные пропуски и разное начало рядов. "
            "Статус «пусто» означает успешный ответ без валидных точек, а не сетевую ошибку. "
            "Сводки не заменяют исходные минутные/суточные ряды."
        )
        note.setWordWrap(True)
        note.setObjectName("muted")
        layout.addWidget(note)
        self.refresh()

    def start_import(self) -> None:
        if self.worker is not None and self.worker.isRunning():
            return
        start, end = self.start_year.value(), self.end_year.value()
        if start > end:
            self.status.setText("Начальный год не может быть позже конечного.")
            return
        self.worker = HistoricalImportWorker(self.database, start, end, self)
        self.worker.progress.connect(self._on_progress)
        self.worker.completed.connect(self._on_completed)
        self.import_button.setEnabled(False)
        self.cancel_button.setEnabled(True)
        self.status.setText(f"Подготовка импорта {start}–{end}…")
        self.worker.start()

    def cancel_import(self) -> None:
        if self.worker is not None and self.worker.isRunning():
            self.worker.cancel()
            self.cancel_button.setEnabled(False)
            self.status.setText("Остановка запрошена; завершается текущий месячный запрос.")

    def _on_progress(self, progress: dict) -> None:
        self.status.setText(
            f"{progress['month']} · месяц {progress['index']} из {progress['total_months']} · "
            f"загружено: {progress['downloaded']} · пропущено: {progress['skipped']} · "
            f"с ошибками: {progress['with_errors']}"
        )
        if progress["index"] % 3 == 0:
            self.refresh()

    def _on_completed(self, result: dict) -> None:
        self.import_button.setEnabled(True)
        self.cancel_button.setEnabled(False)
        state = "остановлен" if result["cancelled"] else "завершён"
        self.status.setText(
            f"Импорт {state}. Успешно обработано: {result['downloaded']} · "
            f"уже имелось: {result['skipped']} · месяцы с ошибками: {result['with_errors']}."
        )
        self.refresh()

    def refresh(self) -> None:
        rows = self.database.list_historical_monthly_indices(limit=10000)
        self.table.setRowCount(len(rows))
        for row_index, row in enumerate(rows):
            if row["state"] == "error":
                state = "Ошибка: " + str(row["error"] or "источник недоступен")
            elif row["state"] == "empty":
                state = "Пусто · ответ получен"
            else:
                state = "Данные получены"
            coverage = row["coverage_percent"]
            values = (
                row["month"], METRIC_LABELS.get(row["metric"], row["metric"]),
                row["sample_count"], row["expected_samples"],
                f"{coverage:.1f}%" if coverage is not None else "—",
                f"{row['minimum']:.4g}" if row["minimum"] is not None else "—",
                f"{row['average']:.4g}" if row["average"] is not None else "—",
                f"{row['maximum']:.4g}" if row["maximum"] is not None else "—",
                state,
            )
            for column, value in enumerate(values):
                self.table.setItem(row_index, column, QTableWidgetItem(str(value)))
        if rows and not (self.worker is not None and self.worker.isRunning()):
            months = sorted({row["month"] for row in rows})
            errors = sum(row["state"] == "error" for row in rows)
            self.status.setText(
                f"В архиве {len(months)} месяцев и {len(rows)} рядов · "
                f"диапазон {months[0]} — {months[-1]} · ошибок источников: {errors}."
            )
        elif not rows and not (self.worker is not None and self.worker.isRunning()):
            self.status.setText("Архив ещё не загружен.")
