"""Интерфейс многомесячного импорта исторических индексов."""
from __future__ import annotations

import csv
from threading import Event

from PySide6.QtCore import QThread, Signal
from PySide6.QtWidgets import (
    QComboBox,
    QFileDialog,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QSpinBox,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from solar_wind.analysis.solar_cycles import align_cycle_months
from solar_wind.data.database import Database
from solar_wind.data.historical_archive import HistoricalIndexArchive

_INDEX_INFO = {
    "F10.7": "GFZ Potsdam Fobs",
    "Ap": "GFZ Potsdam Ap",
    "SYM-H": "WDC Kyoto SYM-H",
    "Sunspot Number": "WDC-SILSO SN V2.0",
    "Sunspot Number (13-month smoothed)": "WDC-SILSO SN MS V2.0",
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
        title = QLabel("Исторический архив солнечных и геомагнитных индексов")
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

        cycle_title = QLabel("Сравнение солнечных циклов по фазе от минимума")
        cycle_title.setObjectName("pageTitle")
        layout.addWidget(cycle_title)
        cycle_note = QLabel(
            "Месяц 0 — официальный месяц минимума WDC-SILSO. Для сглаженного числа пятен "
            "используется отдельный 13-месячный центрированный ряд; последние шесть "
            "месяцев закономерно отсутствуют из-за необходимости будущих значений. "
            "Пропуски не интерполируются. Это сравнение фаз, а не прогноз."
        )
        cycle_note.setWordWrap(True)
        layout.addWidget(cycle_note)
        cycle_controls = QHBoxLayout()
        self.cycle_metric = QComboBox()
        for metric in (
            "F10.7", "Ap", "SYM-H", "Sunspot Number",
            "Sunspot Number (13-month smoothed)",
        ):
            self.cycle_metric.addItem(metric, metric)
        self.cycle_horizon = QComboBox()
        for months in (12, 24, 36, 60, 120):
            self.cycle_horizon.addItem(f"{months} месяцев", months)
        self.cycle_horizon.setCurrentIndex(3)
        self.cycle_metric.currentIndexChanged.connect(self.refresh_cycle_comparison)
        self.cycle_horizon.currentIndexChanged.connect(self.refresh_cycle_comparison)
        cycle_controls.addWidget(QLabel("Индекс:"))
        cycle_controls.addWidget(self.cycle_metric)
        cycle_controls.addWidget(QLabel("Фаза:"))
        cycle_controls.addWidget(self.cycle_horizon)
        self.export_cycle_button = QPushButton("Экспорт CSV")
        self.export_cycle_button.clicked.connect(self.export_cycle_comparison)
        cycle_controls.addWidget(self.export_cycle_button)
        cycle_controls.addStretch()
        layout.addLayout(cycle_controls)
        self.cycle_status = QLabel("Сравнение появится после импорта исторических месяцев.")
        self.cycle_status.setWordWrap(True)
        layout.addWidget(self.cycle_status)
        self.cycle_table = QTableWidget(0, 6)
        self.cycle_table.setHorizontalHeaderLabels([
            "Цикл", "Месяцев от минимума", "Календарный месяц UTC",
            "Среднее значение", "Точек в месяце", "Статус покрытия",
        ])
        self.cycle_table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.cycle_table.setAlternatingRowColors(True)
        self.cycle_table.horizontalHeader().setStretchLastSection(True)
        layout.addWidget(self.cycle_table, 1)
        coverage_title = QLabel("Полнота покрытия по солнечным циклам")
        coverage_title.setObjectName("pageTitle")
        layout.addWidget(coverage_title)
        coverage_note = QLabel(
            "Доля рассчитывается отдельно для каждого цикла как число месяцев "
            "с сохранённой сводкой / выбранный горизонт. Самый длинный пропуск "
            "показывает максимальную последовательность месяцев без данных."
        )
        coverage_note.setWordWrap(True)
        layout.addWidget(coverage_note)
        self.cycle_coverage_table = QTableWidget(0, 5)
        self.cycle_coverage_table.setHorizontalHeaderLabels([
            "Цикл", "Есть данные", "Нет данных", "Покрытие", "Макс. пропуск подряд",
        ])
        self.cycle_coverage_table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.cycle_coverage_table.setAlternatingRowColors(True)
        self.cycle_coverage_table.horizontalHeader().setStretchLastSection(True)
        layout.addWidget(self.cycle_coverage_table)
        self.refresh()
        self.refresh_cycle_comparison()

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
        self.refresh_cycle_comparison()

    def closeEvent(self, event) -> None:
        if self.worker is not None and self.worker.isRunning():
            self.worker.cancel()
            self.worker.wait(60_000)
        super().closeEvent(event)

    def export_cycle_comparison(self) -> None:
        metric = self.cycle_metric.currentData()
        horizon = self.cycle_horizon.currentData()
        safe_metric = "".join(
            character.lower() if character.isalnum() else "-"
            for character in metric
        ).strip("-")
        default_name = f"solar-cycle-{safe_metric}-{horizon}m.csv"
        path, _ = QFileDialog.getSaveFileName(
            self, "Экспорт сравнения солнечных циклов", default_name,
            "CSV (*.csv)",
        )
        if not path:
            return
        records = self.database.list_historical_months(metric, limit=1200)
        rows = align_cycle_months(
            records, metric=metric, months_after_minimum=horizon,
        )
        try:
            with open(path, "w", encoding="utf-8-sig", newline="") as output:
                writer = csv.writer(output)
                writer.writerow([
                    "metric", "cycle", "elapsed_month", "calendar_month_utc",
                    "value", "count", "coverage", "source",
                ])
                for item in rows:
                    writer.writerow([
                        metric, item["cycle"], item["elapsed_month"],
                        item["calendar_month"],
                        "" if item["value"] is None else item["value"],
                        "" if item["value"] is None else item["count"],
                        "available" if item["value"] is not None else "missing",
                        item["source"] or "",
                    ])
        except OSError as exc:
            self.cycle_status.setText(f"Не удалось сохранить CSV: {exc}")
            return
        self.cycle_status.setText(
            f"Экспортировано {len(rows)} строк сравнения в {path}. "
            "Пропуски сохранены пустыми ячейками."
        )

    def refresh_cycle_comparison(self) -> None:
        metric = self.cycle_metric.currentData()
        horizon = self.cycle_horizon.currentData()
        records = self.database.list_historical_months(metric, limit=1200)
        rows = align_cycle_months(
            records, metric=metric, months_after_minimum=horizon,
        )
        self.cycle_table.setRowCount(len(rows))
        present = 0
        for row_index, item in enumerate(rows):
            has_value = item["value"] is not None
            present += int(has_value)
            values = (
                f'Цикл {item["cycle"]}',
                item["elapsed_month"],
                item["calendar_month"],
                f'{item["value"]:.4g}' if has_value else "—",
                item["count"] if has_value else "—",
                "Есть данные" if has_value else "Нет данных",
            )
            for column, value in enumerate(values):
                self.cycle_table.setItem(
                    row_index, column, QTableWidgetItem(str(value))
                )
        total = len(rows)
        percent = 100.0 * present / total if total else 0.0

        cycles = sorted({item["cycle"] for item in rows})
        self.cycle_coverage_table.setRowCount(len(cycles))
        for row_index, cycle in enumerate(cycles):
            cycle_rows = [item for item in rows if item["cycle"] == cycle]
            available = sum(item["value"] is not None for item in cycle_rows)
            missing = len(cycle_rows) - available
            longest_gap = 0
            current_gap = 0
            for item in cycle_rows:
                if item["value"] is None:
                    current_gap += 1
                    longest_gap = max(longest_gap, current_gap)
                else:
                    current_gap = 0
            cycle_percent = 100.0 * available / len(cycle_rows) if cycle_rows else 0.0
            values = (
                f"Цикл {cycle}", f"{available}/{len(cycle_rows)}", str(missing),
                f"{cycle_percent:.1f}%", str(longest_gap),
            )
            for column, value in enumerate(values):
                self.cycle_coverage_table.setItem(
                    row_index, column, QTableWidgetItem(value)
                )

        self.cycle_status.setText(
            f"{metric}: заполнено {present} из {total} месячных точек "
            f"({percent:.1f}%). В выборку включены только сохранённые сводки; "
            "сравниваются одинаковые номера месяцев от официальных минимумов."
        )
