"""Главное окно русскоязычной солнечной обсерватории."""

from __future__ import annotations

import logging

from PySide6.QtCore import QTimer, Qt
from PySide6.QtWidgets import (
    QAbstractItemView, QFrame, QGridLayout, QHBoxLayout, QHeaderView, QLabel,
    QMainWindow, QPushButton, QTabWidget, QTableWidget, QTableWidgetItem,
    QVBoxLayout, QWidget,
)

from solar_wind.data.providers.noaa import flare_class
from solar_wind.ui.live_worker import LiveDataWorker
from solar_wind.ui.solar_page import SolarPage

logger = logging.getLogger(__name__)


class MetricCard(QFrame):
    def __init__(self, title: str, unit: str = "", description: str = "") -> None:
        super().__init__()
        self.setObjectName("metricCard")
        if description:
            self.setToolTip(description)
            self.setToolTipDuration(15000)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(18, 15, 18, 15)
        self.title = QLabel(title)
        self.title.setObjectName("cardTitle")
        if description:
            self.title.setToolTip(description)
            self.title.setToolTipDuration(15000)
        self.value = QLabel("—")
        self.value.setObjectName("cardValue")
        self.unit = QLabel(unit)
        self.unit.setObjectName("cardUnit")
        self.meta = QLabel("Ожидание данных NOAA")
        self.meta.setObjectName("cardMeta")
        self.meta.setWordWrap(True)
        layout.addWidget(self.title)
        row = QHBoxLayout()
        row.addWidget(self.value)
        row.addWidget(self.unit)
        row.addStretch()
        layout.addLayout(row)
        layout.addWidget(self.meta)

    def set_metric(self, metric: dict, *, precision: int = 1,
                   scientific: bool = False) -> None:
        value = metric.get("value")
        if value is None:
            self.value.setText("—")
            self.meta.setText("Нет актуальных данных")
            return
        self.value.setText(f"{value:.2e}" if scientific else f"{value:.{precision}f}")
        timestamp = metric.get("observed_at") or "время не указано"
        source = metric.get("source") or "NOAA SWPC"
        self.meta.setText(f"{source} · измерение: {timestamp} UTC")


class MainWindow(QMainWindow):
    REFRESH_INTERVAL_MS = 60_000

    def __init__(self) -> None:
        super().__init__()
        self.setWindowTitle("Solar Wind — солнечная обсерватория")
        self.resize(1240, 820)
        self.setMinimumSize(940, 640)
        self.worker: LiveDataWorker | None = None

        tabs = QTabWidget()
        tabs.addTab(self._overview_page(), "Обзор")
        tabs.addTab(self._activity_page(), "Активность")
        self.solar_page = SolarPage()
        tabs.addTab(self.solar_page, "Солнце")
        tabs.addTab(self._placeholder_page(
            "Скорость, плотность, температура и магнитное поле солнечного ветра"
        ), "Солнечный ветер")
        tabs.addTab(self._placeholder_page(
            "Kp, Ap, Dst и шкала геомагнитных бурь NOAA"
        ), "Геомагнетизм")
        tabs.addTab(self._placeholder_page(
            "Архивы, диапазоны дат и импорт исторических рядов"
        ), "История")
        tabs.addTab(self._placeholder_page(
            "Графики, сравнение циклов и экспорт результатов"
        ), "Аналитика")
        self.setCentralWidget(tabs)
        self.statusBar().showMessage("Подключение к NOAA SWPC…")

        self.refresh_timer = QTimer(self)
        self.refresh_timer.setInterval(self.REFRESH_INTERVAL_MS)
        self.refresh_timer.timeout.connect(self.refresh_data)
        self.refresh_timer.start()
        QTimer.singleShot(250, self.refresh_data)

    def _overview_page(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        header = QHBoxLayout()
        title = QLabel("Космическая погода · оперативная сводка")
        title.setObjectName("pageTitle")
        header.addWidget(title)
        header.addStretch()
        self.refresh_button = QPushButton("Обновить сейчас")
        self.refresh_button.clicked.connect(self.refresh_data)
        header.addWidget(self.refresh_button)
        layout.addLayout(header)

        self.connection_label = QLabel("NOAA SWPC · проверка соединения…")
        self.connection_label.setObjectName("connection")
        layout.addWidget(self.connection_label)

        grid = QGridLayout()
        grid.setSpacing(12)
        self.cards = {
            "wind_speed": MetricCard(
                "СКОРОСТЬ СОЛНЕЧНОГО ВЕТРА", "км/с",
                "Скорость потока плазмы (главным образом протонов), измеренная у точки наблюдения спутником DSCOVR/ACE перед её приходом к Земле. Типичные значения около 300–800 км/с. Устойчивое ускорение и резкие скачки могут сопровождать корональные выбросы массы и быстрые потоки из корональных дыр. Сама по себе скорость не определяет силу геомагнитной бури: важны также плотность и межпланетное магнитное поле, особенно Bz."
            ),
            "density": MetricCard(
                "ПЛОТНОСТЬ ПРОТОНОВ", "см⁻³",
                "Число протонов в кубическом сантиметре солнечного ветра. Рост плотности означает увеличение количества частиц в потоке и вместе со скоростью может указывать на прохождение ударной волны или плотной оболочки CME. Важны длительность повышения и сопутствующие параметры; один пик плотности не равен геомагнитной буре."
            ),
            "temperature": MetricCard(
                "ТЕМПЕРАТУРА ПРОТОНОВ", "K",
                "Температура протонной компоненты солнечного ветра в кельвинах — характеристика теплового разброса скоростей частиц, а не температуры поверхности Солнца. Повышение может сопровождать сжатие плазмы и ударные структуры. Оценивать её следует вместе со скоростью, плотностью и магнитным полем."
            ),
            "bt": MetricCard(
                "МАГНИТНОЕ ПОЛЕ Bt", "нТл",
                "Модуль межпланетного магнитного поля (IMF), то есть полная величина вектора магнитного поля, измеренная в нанотеслах. Чем сильнее поле, тем больше потенциальное влияние его южной компоненты на магнитосферу. Для оценки геомагнитного воздействия обязательно смотрите также Bz."
            ),
            "bz": MetricCard(
                "КОМПОНЕНТА Bz (GSM)", "нТл",
                "Компонента межпланетного магнитного поля по оси Z в системе GSM. Отрицательный (южный) Bz способствует магнитному пересоединению и передаче энергии солнечного ветра в магнитосферу Земли. Продолжительный отрицательный Bz при достаточно сильном поле и высокой скорости повышает вероятность бури. Положительный Bz обычно менее геоэффективен."
            ),
            "kp": MetricCard(
                "ПЛАНЕТАРНЫЙ ИНДЕКС Kp", "",
                "Планетарный индекс геомагнитной активности от 0 до 9, рассчитываемый по наземным магнитометрам. Это квазилогарифмическая шкала: рост на одну единицу означает заметное усиление возмущений. Ориентировочно Kp=5 соответствует слабой буре G1, 6 — G2, 7 — G3, 8 — G4, 9 — G5. Индекс публикуется с задержкой и не является прямым измерением солнечного ветра."
            ),
            "xray": MetricCard(
                "РЕНТГЕНОВСКИЙ ПОТОК GOES", "Вт/м²",
                "Поток рентгеновского излучения Солнца в диапазоне GOES 0,1–0,8 нм. По его пиковому значению классифицируют вспышки: A, B, C, M и X; каждая следующая буква соответствует увеличению потока в 10 раз. Текущий поток на панели — последнее измерение, а не обязательно пик отдельной вспышки и не запись каталога событий."
            ),
        }
        positions = [
            ("wind_speed", 0, 0), ("density", 0, 1), ("temperature", 0, 2),
            ("bt", 1, 0), ("bz", 1, 1), ("kp", 1, 2), ("xray", 2, 0),
        ]
        for key, row, column in positions:
            grid.addWidget(self.cards[key], row, column)
        layout.addLayout(grid)

        self.flare_label = QLabel("Класс текущего рентгеновского потока: —")
        self.flare_label.setObjectName("flareLabel")
        self.flare_label.setToolTip(
            "Оценочный класс текущего потока GOES 0,1–0,8 нм. "
            "Класс вспышки в официальном каталоге определяется по пиковому потоку "
            "конкретного события; текущая оценка может отличаться."
        )
        layout.addWidget(self.flare_label)
        self.updated_label = QLabel("Время получения: —")
        self.updated_label.setObjectName("muted")
        layout.addWidget(self.updated_label)
        note = QLabel(
            "Данные NOAA SWPC и GOES. Текущий поток и его буквенный класс "
            "не заменяют официальный каталог зарегистрированных вспышек."
        )
        note.setWordWrap(True)
        note.setObjectName("muted")
        layout.addWidget(note)
        layout.addStretch()
        self.setStyleSheet(self.styleSheet() + """
            QLabel#pageTitle { font-size: 21px; font-weight: 650; padding: 8px 0; }
            QLabel#connection { color: palette(highlight); padding: 4px 0 10px 0; }
            QFrame#metricCard { background: palette(alternate-base); border: 1px solid palette(mid);
                                border-radius: 10px; }
            QLabel#cardTitle { color: palette(mid); font-size: 10px; font-weight: 700; }
            QLabel#cardValue { font-size: 27px; font-weight: 650; }
            QLabel#cardUnit { color: palette(mid); padding-bottom: 4px; }
            QLabel#cardMeta, QLabel#muted { color: palette(mid); font-size: 10px; }
            QLabel#flareLabel { font-size: 15px; font-weight: 600; padding: 10px 0; }
            QPushButton { padding: 8px 14px; }
        """)
        return page

    def _activity_page(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        title = QLabel("Каталог рентгеновских вспышек GOES · 7 дней")
        title.setObjectName("pageTitle")
        layout.addWidget(title)
        self.flare_catalog_status = QLabel("Ожидание данных NOAA SWPC…")
        self.flare_catalog_status.setObjectName("muted")
        layout.addWidget(self.flare_catalog_status)
        self.flare_table = QTableWidget(0, 6)
        self.flare_table.setHorizontalHeaderLabels([
            "Пик (UTC)", "Класс", "Начало (UTC)", "Окончание (UTC)",
            "Пиковый поток, Вт/м²", "Спутник",
        ])
        self.flare_table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.flare_table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.flare_table.setAlternatingRowColors(True)
        self.flare_table.verticalHeader().setVisible(False)
        self.flare_table.horizontalHeader().setSectionResizeMode(
            QHeaderView.ResizeMode.ResizeToContents
        )
        self.flare_table.horizontalHeader().setStretchLastSection(True)
        layout.addWidget(self.flare_table)
        source = QLabel(
            "Источник: NOAA SWPC / GOES primary. В каталоге отображаются события "
            "с началом, максимумом и окончанием; значения времени указаны в UTC."
        )
        source.setWordWrap(True)
        source.setObjectName("muted")
        layout.addWidget(source)
        return page

    def refresh_data(self) -> None:
        if self.worker is not None and self.worker.isRunning():
            return
        self.refresh_button.setEnabled(False)
        self.connection_label.setText("NOAA SWPC · получение оперативных данных…")
        self.worker = LiveDataWorker(self)
        self.worker.completed.connect(self._show_snapshot)
        self.worker.failed.connect(self._show_error)
        self.worker.finished.connect(self._worker_finished)
        self.worker.start()

    def _worker_finished(self) -> None:
        if self.worker is not None:
            self.worker.deleteLater()
        self.worker = None
        self.refresh_button.setEnabled(True)

    def _show_flare_events(self, events: list[dict]) -> None:
        self.flare_table.setRowCount(len(events))
        for row_index, event in enumerate(events):
            peak_flux = event.get("max_xrlong")
            values = [
                event.get("max_time", "—").replace("T", " ").replace("Z", ""),
                event.get("max_class", "—"),
                event.get("begin_time", "—").replace("T", " ").replace("Z", ""),
                event.get("end_time", "—").replace("T", " ").replace("Z", ""),
                f"{peak_flux:.3e}" if isinstance(peak_flux, (int, float)) else "—",
                f"GOES-{event.get('satellite', '—')}",
            ]
            for column, value in enumerate(values):
                self.flare_table.setItem(
                    row_index, column, QTableWidgetItem(str(value))
                )
        self.flare_catalog_status.setText(
            f"Событий в каталоге: {len(events)} · обновление выполняется вместе "
            "с оперативной сводкой"
        )

    def _show_snapshot(self, snapshot: dict) -> None:
        metrics = snapshot.get("metrics", {})
        for key, card in self.cards.items():
            metric = metrics.get(key, {})
            precision = 3 if key == "kp" else 2 if key == "xray" else 1
            card.set_metric(metric, precision=precision, scientific=(key == "xray"))

        events = snapshot.get("flare_events", [])
        self._show_flare_events(events)
        self.solar_page.set_flare_events(
            events, snapshot.get("errors", {}).get("flares")
        )
        self.solar_page.set_regions(
            snapshot.get("active_regions", []),
            snapshot.get("active_regions_error"),
        )

        errors = snapshot.get("errors", {})
        if errors:
            logger.warning("Сводка получена с ошибками источников: %s", errors)
        success_count = len(metrics) - sum(
            1 for key in ("wind_speed", "density", "temperature", "bt", "bz", "kp", "xray")
            if metrics.get(key, {}).get("value") is None
        )
        if errors:
            self.connection_label.setText(
                f"NOAA SWPC · частичные данные ({success_count}/7 показателей); "
                f"ошибок источников: {len(errors)}"
            )
            self.statusBar().showMessage("Не все продукты NOAA доступны.")
        else:
            self.connection_label.setText("NOAA SWPC · оперативные данные получены")
            self.statusBar().showMessage("Обновление данных завершено")
        xray = metrics.get("xray", {}).get("value")
        self.flare_label.setText(f"Класс текущего рентгеновского потока: {flare_class(xray)}")
        fetched = snapshot.get("fetched_at")
        self.updated_label.setText(f"Время получения ответа: {fetched or 'неизвестно'}")
        if errors:
            self.statusBar().showMessage("Ошибки: " + "; ".join(errors.values())[:300])

    def _show_error(self, message: str) -> None:
        detail = message.strip() or "Причина не сообщена."
        logger.error("Ошибка обновления обзора: %s", detail)
        self.connection_label.setText(f"NOAA SWPC · ошибка: {detail[:180]}")
        self.connection_label.setToolTip(detail)
        self.statusBar().showMessage(detail[:500])

    @staticmethod
    def _placeholder_page(description: str) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        label = QLabel(description + "\n\nРаздел будет реализован в следующих этапах.")
        label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        label.setWordWrap(True)
        layout.addWidget(label)
        return page

    def closeEvent(self, event) -> None:  # noqa: N802 - Qt API
        self.refresh_timer.stop()
        if self.worker is not None and self.worker.isRunning():
            self.worker.wait(15_000)
        super().closeEvent(event)
