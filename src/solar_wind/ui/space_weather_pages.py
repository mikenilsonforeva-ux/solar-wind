"""Полноценные рабочие разделы солнечного ветра, геомагнетизма и истории."""

from __future__ import annotations

import csv
from datetime import datetime, timedelta, timezone
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QAbstractItemView, QFileDialog, QHBoxLayout, QHeaderView, QLabel, QMessageBox, QPushButton,
    QComboBox, QScrollArea, QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget,
)

from solar_wind.data.database import Database
from solar_wind.data.archive import load_archive, write_json_archive
from solar_wind.analysis.space_weather_assessment import assess_space_weather

try:
    import pyqtgraph as pg
except ImportError:  # графики остаются необязательной возможностью
    pg = None


METRICS = {
    "wind_speed": ("Скорость", "км/с"),
    "density": ("Плотность протонов", "см⁻³"),
    "temperature": ("Температура протонов", "K"),
    "bt": ("Модуль поля Bt", "нТл"),
    "bz": ("Компонента Bz (GSM)", "нТл"),
    "kp": ("Индекс Kp", ""),
    "xray": ("Рентгеновский поток GOES", "Вт/м²"),
    "proton_flux": ("Протоны GOES >10 MeV", "pfu"),
    "f107": ("Поток F10.7", "sfu"),
    "ap": ("Индекс Ap", ""),
    "symh": ("Индекс SYM-H", "нТл"),
    "dst": ("Индекс Dst", "нТл"),
}


def _forecast_g_scale(point: dict) -> str:
    official = str(point.get("noaa_scale") or "").strip()
    if official:
        return official
    try:
        kp = float(point.get("kp"))
    except (TypeError, ValueError):
        return "—"
    # NOAA: Kp 8 and 9- are G4; only Kp 9o is G5.
    thresholds = ((9.0, "G5"), (7.67, "G4"), (6.67, "G3"),
                  (5.67, "G2"), (4.67, "G1"))
    return next((label for threshold, label in thresholds if kp >= threshold), "—")


def _parse_time(value: str | None) -> datetime | None:
    if not value:
        return None
    try:
        result = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None
    if result.tzinfo is None:
        result = result.replace(tzinfo=timezone.utc)
    return result.astimezone(timezone.utc)


class _Chart(QWidget):
    def __init__(self, title: str, y_label: str, parent=None):
        super().__init__(parent)
        layout = QVBoxLayout(self)
        self.note = QLabel("График появится после получения измерений.")
        self.note.setObjectName("muted")
        layout.addWidget(self.note)
        self.plot = None
        if pg is not None:
            self.plot = pg.PlotWidget()
            self.plot.setBackground(None)
            self.plot.showGrid(x=True, y=True, alpha=0.2)
            self.plot.setLabel("left", y_label)
            self.plot.setLabel("bottom", "Номер измерения")
            self.plot.setTitle(title)
            layout.addWidget(self.plot, 1)
        else:
            self.note.setText("Для графиков установите дополнительную зависимость: pip install '.[charts]'.")

    def set_series(self, series: list[tuple[str, list[float]]]) -> None:
        if self.plot is None:
            return
        self.plot.clear()
        count = 0
        for name, values in series:
            clean = [float(v) for v in values if v is not None]
            if not clean:
                continue
            self.plot.plot(
                list(range(len(clean))), clean, name=name,
                pen=pg.mkPen(width=2), symbol=None,
            )
            count += len(clean)
        self.note.setText(f"Точек на графике: {count}" if count else "Нет измерений для графика.")


class SolarWindPage(QWidget):
    """Текущие параметры плазмы и магнитного поля с временными рядами."""

    def __init__(self, parent=None):
        super().__init__(parent)
        layout = QVBoxLayout(self)
        title = QLabel("Параметры межпланетной среды")
        title.setObjectName("pageTitle")
        layout.addWidget(title)
        self.status = QLabel("Ожидание данных NOAA SWPC…")
        layout.addWidget(self.status)
        self.table = QTableWidget(0, 4)
        self.table.setHorizontalHeaderLabels(["Параметр", "Значение", "Единицы", "Время измерения (UTC)"])
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.setAlternatingRowColors(True)
        self.table.horizontalHeader().setStretchLastSection(True)
        layout.addWidget(self.table, 1)
        selector = QHBoxLayout()
        selector.addWidget(QLabel("График показателя:"))
        self.chart_metric = QComboBox()
        for key in ("wind_speed", "density", "temperature", "bt", "bz"):
            self.chart_metric.addItem(METRICS[key][0], key)
        self.chart_metric.currentIndexChanged.connect(self._update_chart)
        selector.addWidget(self.chart_metric)
        selector.addStretch()
        layout.addLayout(selector)
        self.chart = _Chart("История измерений", "Значение")
        layout.addWidget(self.chart, 2)
        self._history = {}

    def update_snapshot(self, snapshot: dict) -> None:
        metrics = snapshot.get("metrics", {})
        keys = ("wind_speed", "density", "temperature", "bt", "bz")
        self.table.setRowCount(len(keys))
        self._history = snapshot.get("wind_history", {})
        for row, key in enumerate(keys):
            metric = metrics.get(key, {})
            value = metric.get("value")
            label, unit = METRICS[key]
            cells = (label, f"{value:.3g}" if value is not None else "—",
                     unit, metric.get("observed_at") or "—")
            for col, text in enumerate(cells):
                self.table.setItem(row, col, QTableWidgetItem(str(text)))
        self._update_chart()
        errors = snapshot.get("errors", {})
        self.status.setText(
            "NOAA SWPC · актуальные измерения получены" if not errors
            else "Частичные данные NOAA · " + "; ".join(errors.values())[:260]
        )

    def _update_chart(self, *_args) -> None:
        key = self.chart_metric.currentData()
        points = self._history.get(key, [])
        values = [point["value"] for point in points if point.get("value") is not None]
        self.chart.set_series([(METRICS[key][0], values)] if values else [])


class GeomagneticPage(QWidget):
    """Геомагнитная активность и доступные измерения Kp."""

    def __init__(self, parent=None):
        super().__init__(parent)
        layout = QVBoxLayout(self)
        title = QLabel("Геомагнитная обстановка")
        title.setObjectName("pageTitle")
        layout.addWidget(title)
        self.current = QLabel("Kp: —")
        self.current.setObjectName("cardValue")
        layout.addWidget(self.current)
        self.explanation = QLabel(
            "Kp — планетарный индекс возмущённости магнитного поля Земли (0–9). "
            "Ориентиры NOAA: Kp 5 — G1, 6 — G2, 7 — G3, 8 — G4, 9 — G5. "
            "Индекс рассчитывается по наземным магнитометрам и публикуется с задержкой."
        )
        self.explanation.setWordWrap(True)
        layout.addWidget(self.explanation)
        self.chart = _Chart("Планетарный индекс Kp", "Kp (0–9)")
        layout.addWidget(self.chart, 1)
        self.table = QTableWidget(0, 2)
        self.table.setHorizontalHeaderLabels(["Время (UTC)", "Kp"])
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.horizontalHeader().setStretchLastSection(True)
        layout.addWidget(self.table, 1)
        self.status = QLabel("Источник: NOAA SWPC")
        layout.addWidget(self.status)

    def update_snapshot(self, snapshot: dict) -> None:
        metric = snapshot.get("metrics", {}).get("kp", {})
        value = metric.get("value")
        self.current.setText(f"Kp: {value:.2f}" if value is not None else "Kp: —")
        history = snapshot.get("kp_history", [])
        self.chart.set_series([("Kp", [p["kp"] for p in history if p.get("kp") is not None])])
        rows = list(reversed(history[-48:]))
        self.table.setRowCount(len(rows))
        for index, point in enumerate(rows):
            self.table.setItem(index, 0, QTableWidgetItem(str(point.get("time_tag") or "—")))
            self.table.setItem(index, 1, QTableWidgetItem(f"{point['kp']:.2f}"))
        self.status.setText(
            f"NOAA SWPC · точек Kp: {len(history)} · измерение: {metric.get('observed_at') or 'время не указано'}"
        )


class HistoryPage(QWidget):
    """Просмотр сохранённых наблюдений и экспорт CSV."""

    def __init__(self, database: Database, parent=None):
        super().__init__(parent)
        self.database = database
        self.rows: list[dict] = []
        layout = QVBoxLayout(self)
        title = QLabel("Локальный архив наблюдений")
        title.setObjectName("pageTitle")
        layout.addWidget(title)
        controls = QHBoxLayout()
        controls.addWidget(QLabel("Период:"))
        self.period = QComboBox()
        self.period.addItem("24 часа", 1)
        self.period.addItem("7 дней", 7)
        self.period.addItem("30 дней", 30)
        self.period.addItem("Всё время", 0)
        self.period.currentIndexChanged.connect(self.refresh)
        controls.addWidget(self.period)
        refresh = QPushButton("Обновить архив")
        refresh.clicked.connect(self.refresh)
        controls.addWidget(refresh)
        load = QPushButton("Импорт архива…")
        load.setToolTip("Загрузить ранее сохранённые наблюдения из CSV или JSON для автономной работы")
        load.clicked.connect(self.import_archive)
        controls.addWidget(load)
        export = QPushButton("Экспорт CSV")
        export.clicked.connect(self.export_csv)
        controls.addWidget(export)
        export_json = QPushButton("Экспорт JSON")
        export_json.clicked.connect(self.export_json)
        controls.addWidget(export_json)
        controls.addStretch()
        layout.addLayout(controls)
        self.status = QLabel("Архив заполняется автоматически при получении измерений.")
        layout.addWidget(self.status)
        self.table = QTableWidget(0, 6)
        self.table.setHorizontalHeaderLabels(["Время наблюдения (UTC)", "Показатель", "Значение", "Единица", "Источник", "Тип"])
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.setAlternatingRowColors(True)
        self.table.horizontalHeader().setStretchLastSection(True)
        layout.addWidget(self.table, 1)

    def refresh(self, *_args) -> None:
        days = self.period.currentData()
        since = (datetime.now(timezone.utc) - timedelta(days=days)).isoformat() if days else None
        self.rows = self.database.list_observations(since=since, limit=10000)
        self.table.setRowCount(len(self.rows))
        for row, item in enumerate(self.rows):
            label = METRICS.get(item["metric"], (item["metric"],))[0]
            values = (item["observed_at"], label, item["value"], item["unit"], item["source"], item["kind"])
            for col, value in enumerate(values):
                self.table.setItem(row, col, QTableWidgetItem("—" if value is None else str(value)))
        self.status.setText(f"Записей в выбранном периоде: {len(self.rows)}")

    def import_archive(self) -> None:
        path, _ = QFileDialog.getOpenFileName(
            self, "Импорт архива наблюдений", "",
            "Архивы Solar Wind (*.csv *.json);;CSV (*.csv);;JSON (*.json)",
        )
        if not path:
            return
        try:
            observations, skipped = load_archive(Path(path))
            inserted = self.database.import_observations(observations)
            self.refresh()
        except (OSError, ValueError, csv.Error) as exc:
            QMessageBox.warning(self, "Не удалось импортировать архив", str(exc))
            return
        self.status.setText(
            f"Импортировано новых записей: {inserted} · дубликатов: "
            f"{len(observations) - inserted} · пропущено некорректных: {skipped}"
        )
        QMessageBox.information(
            self, "Импорт архива завершён",
            f"Новых записей: {inserted}\\nДубликатов: {len(observations) - inserted}"
            f"\\nНекорректных строк пропущено: {skipped}",
        )

    def export_csv(self) -> None:
        path, _ = QFileDialog.getSaveFileName(self, "Экспорт архива", "solar-wind-history.csv", "CSV (*.csv)")
        if not path:
            return
        fields = ["observed_at", "received_at", "metric", "value", "unit", "source", "kind", "quality"]
        with Path(path).open("w", newline="", encoding="utf-8-sig") as stream:
            writer = csv.DictWriter(stream, fieldnames=fields)
            writer.writeheader()
            writer.writerows(self.rows)
        QMessageBox.information(self, "Экспорт завершён", f"Сохранено записей: {len(self.rows)}")

    def export_json(self) -> None:
        path, _ = QFileDialog.getSaveFileName(
            self, "Экспорт архива JSON", "solar-wind-history.json", "JSON (*.json)"
        )
        if not path:
            return
        try:
            write_json_archive(Path(path), self.rows)
        except OSError as exc:
            QMessageBox.warning(self, "Не удалось сохранить архив", str(exc))
            return
        QMessageBox.information(self, "Экспорт завершён", f"Сохранено записей: {len(self.rows)}")


class AnalyticsPage(QScrollArea):
    """Сравнительные графики сохранённых рядов и выгрузка данных."""

    def __init__(self, database: Database, parent=None):
        super().__init__(parent)
        self.database = database
        self.setWidgetResizable(True)
        content = QWidget()
        self.setWidget(content)
        layout = QVBoxLayout(content)
        title = QLabel("Аналитика и сравнение показателей")
        title.setObjectName("pageTitle")
        layout.addWidget(title)
        assessment_title = QLabel("Текущая оценка космической погоды")
        assessment_title.setObjectName("pageTitle")
        layout.addWidget(assessment_title)
        self.assessment_status = QLabel("Ожидание оперативных или архивных данных…")
        self.assessment_status.setWordWrap(True)
        self.assessment_status.setObjectName("cardValue")
        layout.addWidget(self.assessment_status)
        self.assessment_details = {}
        for key, heading in (
            ("geomagnetic", "Геомагнитная буря"),
            ("geomagnetic_effect", "Возможные технологические эффекты"),
            ("solar_radiation", "Рентгеновская активность / шкала R"),
            ("solar_radiation_effect", "Порог NOAA R"),
            ("particle_radiation", "Солнечная радиационная буря / шкала S"),
            ("particle_radiation_effect", "Порог NOAA S"),
            ("solar_wind", "Условия солнечного ветра"),
            ("flares", "Вспышки"),
            ("active_regions", "Активные области и магнитная сложность"),
            ("health", "Оценка влияния на здоровье"),
            ("source", "Достоверность и источники"),
        ):
            label = QLabel(f"{heading}: ожидаются данные.")
            label.setWordWrap(True)
            label.setTextInteractionFlags(label.textInteractionFlags() | Qt.TextInteractionFlag.TextSelectableByMouse)
            self.assessment_details[key] = label
            layout.addWidget(label)
        forecast_title = QLabel("Прогноз геомагнитной активности NOAA · до 72 часов (3-часовые интервалы)")
        forecast_title.setObjectName("pageTitle")
        layout.addWidget(forecast_title)
        self.forecast_status = QLabel("Ожидание прогноза NOAA или архивных данных…")
        self.forecast_status.setWordWrap(True)
        self.forecast_status.setObjectName("muted")
        layout.addWidget(self.forecast_status)
        self.forecast_table = QTableWidget(0, 4)
        self.forecast_table.setHorizontalHeaderLabels(["Время (местное)", "Kp", "Шкала G", "Тип данных"])
        self.forecast_table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.forecast_table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.forecast_table.setAlternatingRowColors(True)
        self.forecast_table.verticalHeader().setVisible(False)
        self.forecast_table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.ResizeToContents)
        self.forecast_table.horizontalHeader().setStretchLastSection(True)
        layout.addWidget(self.forecast_table)

        controls = QHBoxLayout()
        self.metric_selector = QComboBox()
        for key, (label, unit) in METRICS.items():
            self.metric_selector.addItem(f"{label} ({unit})" if unit else label, key)
        controls.addWidget(QLabel("Показатель:"))
        controls.addWidget(self.metric_selector)
        self.period = QComboBox()
        self.period.addItem("24 часа", 1)
        self.period.addItem("7 дней", 7)
        self.period.addItem("30 дней", 30)
        self.period.addItem("365 дней", 365)
        self.period.addItem("Всё время", 0)
        self.period.currentIndexChanged.connect(self.refresh)
        self.metric_selector.currentIndexChanged.connect(self.refresh)
        controls.addWidget(self.period)
        button = QPushButton("Построить")
        button.clicked.connect(self.refresh)
        controls.addWidget(button)
        controls.addStretch()
        layout.addLayout(controls)
        self.chart = _Chart("Исторический ряд", "Значение")
        layout.addWidget(self.chart, 1)
        self.summary = QLabel("График строится по сохранённым измерениям; прогнозы не смешиваются с наблюдениями.")
        self.summary.setWordWrap(True)
        layout.addWidget(self.summary)

        monthly_title = QLabel("Долгосрочная статистика по месяцам (UTC)")
        monthly_title.setObjectName("pageTitle")
        layout.addWidget(monthly_title)
        self.monthly_status = QLabel(
            "Сводка использует только фактические наблюдения, уже находящиеся в локальном архиве. "
            "Пустые месяцы не интерполируются."
        )
        self.monthly_status.setWordWrap(True)
        self.monthly_status.setObjectName("muted")
        layout.addWidget(self.monthly_status)
        self.monthly_table = QTableWidget(0, 5)
        self.monthly_table.setHorizontalHeaderLabels(
            ["Месяц UTC", "Измерений", "Минимум", "Среднее", "Максимум"]
        )
        self.monthly_table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.monthly_table.setAlternatingRowColors(True)
        self.monthly_table.verticalHeader().setVisible(False)
        self.monthly_table.horizontalHeader().setSectionResizeMode(
            QHeaderView.ResizeMode.ResizeToContents
        )
        self.monthly_table.horizontalHeader().setStretchLastSection(True)
        layout.addWidget(self.monthly_table)
        self.refresh()


    def update_assessment(self, snapshot: dict) -> None:
        assessment = assess_space_weather(snapshot)
        self.assessment_status.setText(
            "Геомагнитная обстановка: " + assessment["geomagnetic"]
            + " · " + assessment["solar_radiation"]
            + " · " + assessment["particle_radiation"]
        )
        for key, label in self.assessment_details.items():
            label.setText(label.text().split(": ", 1)[0] + ": " + assessment[key])

    def update_forecast(self, snapshot: dict) -> None:
        points = snapshot.get("kp_forecast", [])
        fetched = _parse_time(snapshot.get("forecast_fetched_at") or snapshot.get("fetched_at"))
        now = datetime.now(timezone.utc)
        self.forecast_table.setRowCount(len(points))
        for row_index, point in enumerate(points):
            stamp = _parse_time(point.get("time_tag"))
            local_stamp = stamp.astimezone() if stamp else None
            values = [
                local_stamp.strftime("%d.%m %H:%M") if local_stamp else "—",
                f"{float(point.get('kp')):.2f}" if point.get("kp") is not None else "—",
                _forecast_g_scale(point),
                "Прогноз" if point.get("status") == "predicted" else "Оценка NOAA",
            ]
            for column, value in enumerate(values):
                self.forecast_table.setItem(row_index, column, QTableWidgetItem(str(value)))
        if not points:
            self.forecast_status.setText("Прогноз NOAA недоступен и отсутствует в локальном архиве.")
        elif fetched is None:
            self.forecast_status.setText(f"Точек прогноза: {len(points)} · время выпуска неизвестно; актуальность не подтверждена.")
        else:
            age_hours = max(0.0, (now - fetched).total_seconds() / 3600)
            freshness = "АКТУАЛЬНЫЙ выпуск" if age_hours <= 18 else "УСТАРЕВШИЙ выпуск"
            peak = max(points, key=lambda point: float(point.get("kp") or 0))
            peak_time = _parse_time(peak.get("time_tag"))
            peak_when = peak_time.astimezone().strftime("%d.%m %H:%M") if peak_time else "время неизвестно"
            peak_scale = _forecast_g_scale(peak)
            expected = f"Максимум прогноза: Kp {float(peak.get('kp') or 0):.2f}"
            if peak_scale != "—":
                expected += f" ({peak_scale})"
            expected += f" · {peak_when}."
            storm_note = (
                "В прогнозе достигается порог геомагнитной бури G1."
                if peak_scale != "—" else "Порог G1 в прогнозных интервалах не достигается."
            )
            self.forecast_status.setText(
                f"{freshness} · получен {fetched.astimezone().strftime('%d.%m.%Y %H:%M %Z')} · "
                f"возраст {age_hours:.1f} ч · {len(points)} трёхчасовых интервалов. "
                f"{expected} {storm_note} Прогноз не является измерением."
            )

    def refresh(self, *_args) -> None:
        key = self.metric_selector.currentData()
        days = self.period.currentData()
        since = (
            (datetime.now(timezone.utc) - timedelta(days=days)).isoformat()
            if days else None
        )
        rows = self.database.list_observations(metric=key, since=since, limit=100000)
        values = [row["value"] for row in rows
                  if row["value"] is not None and row["kind"] == "observation"]
        self.chart.set_series([(METRICS[key][0], values)])
        if values:
            self.summary.setText(
                f"{METRICS[key][0]}: {len(values)} фактических измерений · минимум {min(values):.4g} · "
                f"максимум {max(values):.4g} · среднее {sum(values) / len(values):.4g}. "
                "Прогнозы и расчётные ряды исключены. Источник и время доступны во вкладке «История»."
            )
        else:
            self.summary.setText(
                "В выбранном периоде нет фактических измерений. Дождитесь обновления или импортируйте архив."
            )

        monthly = self.database.monthly_statistics(key, since=since, limit=240)
        self.monthly_table.setRowCount(len(monthly))
        for row_index, item in enumerate(monthly):
            row_values = (
                item["month"], item["count"], item["minimum"],
                item["average"], item["maximum"],
            )
            for column, value in enumerate(row_values):
                display = str(value) if column < 2 else f"{value:.4g}"
                self.monthly_table.setItem(row_index, column, QTableWidgetItem(display))
        if monthly:
            self.monthly_status.setText(
                f"Показано месяцев: {len(monthly)} · период архива: {monthly[0]['month']} — "
                f"{monthly[-1]['month']} UTC. Средние значения рассчитаны только по имеющимся "
                "наблюдениям; различная полнота данных по месяцам может влиять на сравнение."
            )
        else:
            self.monthly_status.setText(
                "В архиве пока нет фактических наблюдений для этого показателя."
            )
