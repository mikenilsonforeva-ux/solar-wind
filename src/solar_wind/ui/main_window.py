"""Главное окно русскоязычной солнечной обсерватории."""

from __future__ import annotations

import logging
from datetime import datetime, timezone, timedelta

from PySide6.QtCore import QTimer, Qt
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import (
    QAbstractItemView, QCheckBox, QFrame, QGridLayout, QHBoxLayout, QHeaderView, QLabel,
    QMainWindow, QPushButton, QSystemTrayIcon, QTabWidget, QTableWidget, QTableWidgetItem,
    QVBoxLayout, QWidget,
)

from solar_wind.analysis.alerts import AlertEngine, AlertEvent
from solar_wind.analysis.freshness import age_seconds, format_age
from solar_wind.analysis.event_linking import STATUS_TEXT
from solar_wind.data.providers.noaa import flare_class
from solar_wind.data.database import Database
from solar_wind.config import app_data_dir
from solar_wind.models.observation import DataKind, Observation
from solar_wind.data.persistence import persist_snapshot
from solar_wind.analysis.geomagnetic import kp_to_g_scale
from solar_wind.analysis.event_timeline import build_event_timeline
from solar_wind.analysis.cme_impact import assess_cme_impacts
from solar_wind.ui.space_weather_pages import AnalyticsPage, HistoryPage
from solar_wind.ui.geomagnetic_page import GeomagneticPage
from solar_wind.ui.solar_indices_page import SolarIndicesPage
from solar_wind.ui.historical_archive_page import HistoricalArchivePage
from solar_wind.ui.aurora_page import AuroraPage
from solar_wind.ui.solar_wind_page import SolarWindPage
from solar_wind.ui.cme_page import CmePage
from solar_wind.ui.live_worker import LiveDataWorker
from solar_wind.ui.solar_page import SolarPage

logger = logging.getLogger(__name__)

LIVE_METRIC_STALE_LIMITS = {
    "wind_speed": 900,
    "density": 900,
    "temperature": 900,
    "bt": 900,
    "bz": 900,
    "kp": 14_400,
    "xray": 900,
}


def metric_for_display(metric: dict, archived_row: dict | None = None) -> dict:
    """Use the latest archived value for display when the live endpoint has no value."""
    result = dict(metric or {})
    if result.get("value") is not None or not archived_row or archived_row.get("value") is None:
        return result
    result.update({
        "value": archived_row["value"],
        "observed_at": archived_row.get("observed_at"),
        "source": f"Локальный архив · {archived_row.get('source') or 'NOAA SWPC'}",
        "unit": archived_row.get("unit") or result.get("unit") or "",
    })
    return result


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

    def set_metric(
        self, metric: dict, *, precision: int = 1, scientific: bool = False,
        stale_after_seconds: float = 1200,
    ) -> None:
        value = metric.get("value")
        if value is None:
            self.value.setText("—")
            self.meta.setText("Нет актуальных данных")
            return
        self.value.setText(f"{value:.2e}" if scientific else f"{value:.{precision}f}")
        timestamp = metric.get("observed_at")
        source = metric.get("source") or "NOAA SWPC"
        age = age_seconds(timestamp)
        stale = None if age is None else age > stale_after_seconds
        if stale is True:
            state = f"УСТАРЕЛО · {format_age(age)}"
        elif stale is False:
            state = format_age(age)
        else:
            state = "возраст неизвестен"
        observed = timestamp or "время не указано"
        self.meta.setText(f"{source} · измерение: {observed} UTC · {state}")


class MainWindow(QMainWindow):
    REFRESH_INTERVAL_MS = 60_000

    def __init__(self, database: Database | None = None) -> None:
        super().__init__()
        self.database = database or Database(app_data_dir() / "solar_wind.sqlite3")
        self.database.initialize()
        self.setWindowTitle("Solar Wind — солнечная обсерватория")
        self.resize(1240, 820)
        self.setMinimumSize(940, 640)
        self.worker: LiveDataWorker | None = None
        self.offline_mode = False
        self.alert_engine = AlertEngine()
        self.notifications_enabled = True
        self.alert_log: list[AlertEvent] = []
        self.tray: QSystemTrayIcon | None = None

        tabs = QTabWidget()
        tabs.addTab(self._overview_page(), "Обзор")
        tabs.addTab(self._activity_page(), "Активность")
        self.solar_page = SolarPage()
        tabs.addTab(self.solar_page, "Солнце")
        self.wind_page = SolarWindPage()
        tabs.addTab(self.wind_page, "Солнечный ветер")
        self.geomagnetic_page = GeomagneticPage()
        tabs.addTab(self.geomagnetic_page, "Геомагнетизм")
        self.solar_indices_page = SolarIndicesPage()
        tabs.addTab(self.solar_indices_page, "Солнечные индексы")
        self.historical_archive_page = HistoricalArchivePage(self.database)
        tabs.addTab(self.historical_archive_page, "Исторический архив")
        self.aurora_page = AuroraPage()
        tabs.addTab(self.aurora_page, "Полярные сияния")
        self.cme_page = CmePage()
        tabs.addTab(self.cme_page, "CME")
        self.history_page = HistoryPage(self.database)
        tabs.addTab(self.history_page, "История")
        self.analytics_page = AnalyticsPage(self.database)
        tabs.addTab(self.analytics_page, "Аналитика")
        self.setCentralWidget(tabs)
        self.statusBar().showMessage("Подключение к NOAA SWPC…")
        self._load_cached_observations()

        self.refresh_timer = QTimer(self)
        self.refresh_timer.setInterval(self.REFRESH_INTERVAL_MS)
        self.refresh_timer.timeout.connect(self.refresh_data)
        self.refresh_timer.start()
        QTimer.singleShot(250, self.refresh_data)

    def _overview_page(self) -> QWidget:
        page = QWidget()
        page.setObjectName("overviewPage")
        layout = QVBoxLayout(page)
        header = QHBoxLayout()
        title = QLabel("Космическая погода · оперативная сводка")
        title.setObjectName("pageTitle")
        header.addWidget(title)
        header.addStretch()
        self.refresh_button = QPushButton("Обновить сейчас")
        self.refresh_button.clicked.connect(self.refresh_data)
        header.addWidget(self.refresh_button)
        self.offline_toggle = QCheckBox("Автономный режим")
        self.offline_toggle.setToolTip(
            "Отключает сетевое обновление и оставляет работу с импортированным локальным архивом."
        )
        self.offline_toggle.toggled.connect(self._set_offline_mode)
        header.addWidget(self.offline_toggle)
        self.notifications_toggle = QCheckBox("Уведомления")
        self.notifications_toggle.setChecked(True)
        self.notifications_toggle.setToolTip(
            "Вспышки M5+, геомагнитные бури G1+, устойчивый южный Bz и CME, "
            "направленные к Земле по модели. Повторы подавляются."
        )
        self.notifications_toggle.toggled.connect(self._set_notifications)
        header.addWidget(self.notifications_toggle)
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
            QWidget#overviewPage QLabel#cardTitle {
                color: palette(text); font-size: 11px; font-weight: 700;
            }
            QWidget#overviewPage QLabel#cardValue {
                color: palette(text); font-size: 27px; font-weight: 650;
            }
            QWidget#overviewPage QLabel#cardUnit {
                color: palette(text); padding-bottom: 4px; font-size: 12px;
            }
            QWidget#overviewPage QLabel#cardMeta,
            QWidget#overviewPage QLabel#muted {
                color: palette(text); font-size: 11px;
            }
            QWidget#overviewPage QLabel#flareLabel {
                color: palette(text); font-size: 15px; font-weight: 600; padding: 10px 0;
            }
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
        self.flare_table = QTableWidget(0, 9)
        self.flare_table.setHorizontalHeaderLabels([
            "Пик (UTC)", "Класс", "Начало (UTC)", "Окончание (UTC)",
            "Пиковый поток, Вт/м²", "Спутник", "Область (DONKI)", "CME", "Контекст NOAA SRS",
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

    def _load_cached_observations(self) -> None:
        """Показывает локальный архив сразу при запуске, даже без сети."""
        self.history_page.refresh()
        self.analytics_page.refresh()
        cutoff = (datetime.now(timezone.utc) - timedelta(days=7)).isoformat()
        metrics = {}
        wind_history = {}
        for key in ("wind_speed", "density", "temperature", "bt", "bz", "kp", "xray", "proton_flux"):
            rows = self.database.list_observations(metric=key, since=cutoff, limit=10000)
            if not rows:
                continue
            latest = rows[-1]
            metrics[key] = {
                "value": latest["value"],
                "observed_at": latest["observed_at"],
                "source": latest["source"],
                "unit": latest["unit"],
            }
            if key in ("wind_speed", "density", "temperature", "bt", "bz"):
                wind_history[key] = rows[-1440:]
        forecast_rows = self.database.list_observations(metric="kp_forecast", limit=200)
        forecast = [
            {"time_tag": row["observed_at"], "kp": row["value"],
             "status": (row.get("quality") or "predicted").split("|", 1)[0],
             "noaa_scale": (row.get("quality") or "").split("|", 1)[1]
             if "|" in (row.get("quality") or "") else ""}
            for row in forecast_rows if row["value"] is not None
        ]
        forecast_fetched_at = max((row["received_at"] for row in forecast_rows), default=None)
        has_solar_indices = any(self.database.list_observations(metric=key, since=cutoff, limit=1)
                                for key in ("f107", "ap", "symh"))
        if not metrics and not forecast and not has_solar_indices:
            self.connection_label.setText(
                "Нет локальных наблюдений или прогноза · подключитесь к сети или импортируйте архив"
            )
            return
        snapshot = {
            "metrics": metrics,
            "kp_forecast": forecast,
            "forecast_fetched_at": forecast_fetched_at,
            "wind_history": wind_history,
            "kp_history": [
                {"kp": row["value"], "time_tag": row["observed_at"]}
                for row in self.database.list_observations(metric="kp", since=cutoff, limit=10000)
                if row["value"] is not None
            ],
        }
        wind_rows = []
        mag_rows = []
        for metric, field in (("wind_speed", "speed"), ("density", "density"),
                              ("temperature", "temperature")):
            for row in wind_history.get(metric, []):
                wind_rows.append({"time_tag": row["observed_at"], field: row["value"]})
        for metric, field in (("bt", "bt"), ("bz", "bz")):
            for row in wind_history.get(metric, []):
                mag_rows.append({"time_tag": row["observed_at"], field: row["value"]})
        snapshot["wind_history"] = self._merge_series_rows(wind_rows)
        snapshot["mag_history"] = self._merge_series_rows(mag_rows)
        snapshot["cme_impact"] = assess_cme_impacts(
            snapshot.get("cme", []),
            wind_history=snapshot["wind_history"],
            mag_history=snapshot["mag_history"],
            kp_history=snapshot.get("kp_history", []),
            dst_history=(snapshot.get("geomagnetic") or {}).get("dst_history", []),
        )
        snapshot["geomagnetic"] = {
            "dst_history": [
                {"time_tag": row["observed_at"], "dst": row["value"]}
                for row in self.database.list_observations(metric="dst", since=cutoff, limit=1440)
                if row["value"] is not None
            ]
        }
        snapshot["g_scale_estimate"] = kp_to_g_scale(metrics.get("kp", {}).get("value"))
        self.wind_page.set_data(snapshot)
        self.geomagnetic_page.set_data(snapshot)
        self.solar_indices_page.set_data({
            "f107_history": [{"time_tag": row["observed_at"], "flux": row["value"]}
                             for row in self.database.list_observations(metric="f107", since=cutoff, limit=1000)
                             if row["value"] is not None],
            "ap_history": [{"time_tag": row["observed_at"], "ap": row["value"],
                            "status": row.get("quality") or "stored"}
                           for row in self.database.list_observations(metric="ap", since=cutoff, limit=1000)
                           if row["value"] is not None],
            "symh_history": [{"time_tag": row["observed_at"], "symh": row["value"],
                              "version_code": row.get("quality")}
                             for row in self.database.list_observations(
                                 metric="symh",
                                 since=(datetime.now(timezone.utc) - timedelta(hours=6)).isoformat(),
                                 limit=1000)
                             if row["value"] is not None],
        })
        self.aurora_page.set_data(snapshot.get("aurora"), snapshot.get("aurora_error"))
        self.aurora_page.set_conditions(
            snapshot.get("aurora_conditions"), snapshot.get("aurora_conditions_error")
        )
        self.cme_page.set_events([], "CME ещё не сохранены в локальном архиве")
        self.cme_page.set_event_timeline([], "локальная история связей пока не сохраняется")
        self.analytics_page.update_assessment(snapshot)
        self.analytics_page.update_forecast(snapshot)
        for key, card in self.cards.items():
            card.set_metric(
                metrics.get(key, {}),
                precision=3 if key == "kp" else 2 if key == "xray" else 1,
                scientific=(key == "xray"),
            )
        self.connection_label.setText(
            "Локальный архив · показаны сохранённые измерения (не оперативные данные)"
        )
        self.updated_label.setText("Время загрузки: локальная база данных")

    @staticmethod
    def _merge_series_rows(rows: list[dict]) -> list[dict]:
        merged: dict[str, dict] = {}
        for row in rows:
            stamp = row.get("time_tag")
            if not stamp:
                continue
            merged.setdefault(stamp, {"time_tag": stamp}).update(
                {key: value for key, value in row.items() if key != "time_tag"}
            )
        return [merged[key] for key in sorted(merged)]

    def _set_offline_mode(self, enabled: bool) -> None:
        self.offline_mode = enabled
        if enabled:
            self.refresh_timer.stop()
            self.refresh_button.setEnabled(False)
            self.connection_label.setText(
                "Автономный режим · используются только локальные архивные данные"
            )
            self.statusBar().showMessage("Сетевые запросы отключены · доступен локальный архив")
        else:
            self.refresh_button.setEnabled(True)
            self.refresh_timer.start()
            self.connection_label.setText("NOAA SWPC · возобновление оперативного обновления…")
            self.refresh_data()

    def refresh_data(self) -> None:
        if self.offline_mode:
            return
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
        self.refresh_button.setEnabled(not self.offline_mode)

    def _show_flare_events(self, events: list[dict], active_regions: list[dict] | None = None) -> None:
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
                self._region_text(event),
                ", ".join(event.get("cme_ids") or []) or "—",
                self._active_region_context(event, active_regions or []),
            ]
            for column, value in enumerate(values):
                self.flare_table.setItem(
                    row_index, column, QTableWidgetItem(str(value))
                )
        self.flare_catalog_status.setText(
            f"Событий в каталоге: {len(events)} · обновление выполняется вместе "
            "с оперативной сводкой"
        )

    @staticmethod
    def _region_text(event: dict) -> str:
        status = event.get("link_status")
        if status is None:
            return "—"
        if status == "matched":
            region = event.get("region")
            where = f"AR {region}" if region else "область не указана"
            location = event.get("source_location")
            return f"{where} · {location}" if location and location != "—" else where
        return STATUS_TEXT.get(status, "—")

    @staticmethod
    def _active_region_context(event: dict, active_regions: list[dict]) -> str:
        """Добавляет сведения SRS только по точному номеру NOAA-региона."""
        if event.get("link_status") != "matched":
            return "нет подтверждённой связи с DONKI"
        region = event.get("region")
        if not isinstance(region, int):
            return "область в DONKI не указана"
        match = next((item for item in active_regions
                      if isinstance(item, dict) and item.get("region") == region), None)
        if match is None:
            return f"AR {region}: нет записи в текущем SRS"
        area = match.get("area")
        spots = match.get("number_spots")
        magnetic = match.get("magnetic_class") or "—"
        observed = match.get("observed_date") or "дата неизвестна"
        area_text = f"{area:g}" if isinstance(area, (int, float)) else "—"
        spots_text = str(spots) if isinstance(spots, int) else "—"
        return (f"SRS {observed} · площадь {area_text} · пятен {spots_text} "
                f"· магнитный класс {magnetic}")

    def _set_notifications(self, enabled: bool) -> None:
        self.notifications_enabled = enabled

    def _notify(self, snapshot: dict) -> None:
        """Показывает новые события; при выключенных уведомлениях состояние всё равно
        обновляется, чтобы при включении не пришла вся накопленная история."""
        try:
            events = self.alert_engine.evaluate(snapshot)
        except Exception:  # noqa: BLE001 - уведомления не должны ломать обновление
            logger.exception("Ошибка расчёта уведомлений")
            return
        if not events or not self.notifications_enabled:
            return
        self.alert_log.extend(events)
        del self.alert_log[:-200]
        for event in events:
            text = f"{event.message} [{event.data_kind}]"
            logger.info("Уведомление: %s — %s", event.title, text)
            if self.tray is None and QSystemTrayIcon.isSystemTrayAvailable():
                self.tray = QSystemTrayIcon(QIcon(), self)
                self.tray.show()
            if self.tray is not None:
                self.tray.showMessage(event.title, text, QSystemTrayIcon.MessageIcon.Warning, 15000)
        self.statusBar().showMessage("Уведомление: " + events[-1].title, 20000)

    def _persist_metrics(self, metrics: dict) -> None:
        received = datetime.now(timezone.utc)
        for key, metric in metrics.items():
            value = metric.get("value")
            observed = metric.get("observed_at")
            if value is None or not observed:
                continue
            try:
                timestamp = datetime.fromisoformat(str(observed).replace("Z", "+00:00"))
                if timestamp.tzinfo is None:
                    timestamp = timestamp.replace(tzinfo=timezone.utc)
            except ValueError:
                logger.warning("Некорректное время измерения %s: %r", key, observed)
                continue
            try:
                self.database.save_observation(Observation(
                    metric=key,
                    value=float(value),
                    unit=str(metric.get("unit") or ""),
                    observed_at=timestamp,
                    received_at=received,
                    source=str(metric.get("source") or "NOAA SWPC"),
                    kind=DataKind.OBSERVATION,
                ))
            except (TypeError, ValueError):
                logger.exception("Не удалось сохранить наблюдение %s", key)

    def _persist_history_series(self, snapshot: dict) -> None:
        received = datetime.now(timezone.utc)
        observations = []
        series = (
            ("kp", snapshot.get("kp_history", []), "kp", "", "NOAA SWPC"),
            ("xray", snapshot.get("xray_history", []), "flux", "Вт/м²", "GOES"),
            ("proton_flux", snapshot.get("proton_history", []), "flux", "pfu", "GOES >10 MeV protons"),
        )
        for metric, points, field, unit, source in series:
            for point in points:
                value = point.get(field)
                observed = point.get("time_tag")
                if value is None or not observed:
                    continue
                try:
                    timestamp = datetime.fromisoformat(str(observed).replace("Z", "+00:00"))
                    if timestamp.tzinfo is None:
                        timestamp = timestamp.replace(tzinfo=timezone.utc)
                    observations.append(Observation(
                        metric=metric, value=float(value), unit=unit,
                        observed_at=timestamp, received_at=received,
                        source=source, kind=DataKind.OBSERVATION,
                    ))
                except (TypeError, ValueError):
                    logger.debug("Пропущена некорректная точка %s: %r", metric, point)
        self.database.save_observations(observations)

    def _persist_forecast(self, points: list[dict], fetched_at: str | None) -> None:
        if not points or not fetched_at:
            return
        try:
            received = datetime.fromisoformat(str(fetched_at).replace("Z", "+00:00"))
            if received.tzinfo is None:
                received = received.replace(tzinfo=timezone.utc)
        except ValueError:
            logger.warning("Некорректное время выпуска прогноза NOAA: %r", fetched_at)
            return
        observations = []
        for point in points:
            try:
                stamp = datetime.fromisoformat(str(point["time_tag"]).replace("Z", "+00:00"))
                if stamp.tzinfo is None:
                    stamp = stamp.replace(tzinfo=timezone.utc)
                value = float(point["kp"])
                if not 0 <= value <= 9:
                    continue
                observations.append(Observation(
                    metric="kp_forecast", value=value, unit="Kp",
                    observed_at=stamp, received_at=received,
                    source="NOAA SWPC planetary Kp forecast",
                    kind=DataKind.FORECAST, quality=(str(point.get("status") or "predicted") + "|" + str(point.get("noaa_scale") or "")),
                ))
            except (KeyError, TypeError, ValueError):
                logger.debug("Пропущена некорректная точка прогноза: %r", point)
        self.database.replace_forecast_observations(observations)

    def _show_snapshot(self, snapshot: dict) -> None:
        metrics = snapshot.get("metrics", {})
        self._persist_metrics(metrics)
        self._persist_history_series(snapshot)
        self._persist_forecast(snapshot.get("kp_forecast", []), snapshot.get("fetched_at"))
        try:
            persist_snapshot(self.database, snapshot)
        except Exception:  # noqa: BLE001 - ошибка архива не должна ломать интерфейс
            logger.exception("Не удалось сохранить дополнительные ряды снимка")
        cutoff = (datetime.now(timezone.utc) - timedelta(hours=24)).isoformat()
        wind_history = {
            key: self.database.list_observations(metric=key, since=cutoff, limit=1440)
            for key in ("wind_speed", "density", "temperature", "bt", "bz")
        }
        wind_rows = []
        mag_rows = []
        for metric, field in (("wind_speed", "speed"), ("density", "density"),
                              ("temperature", "temperature")):
            wind_rows.extend(
                {"time_tag": row["observed_at"], field: row["value"]}
                for row in wind_history[metric] if row["value"] is not None
            )
        for metric, field in (("bt", "bt"), ("bz", "bz")):
            mag_rows.extend(
                {"time_tag": row["observed_at"], field: row["value"]}
                for row in wind_history[metric] if row["value"] is not None
            )
        snapshot["wind_history"] = self._merge_series_rows(wind_rows)
        snapshot["mag_history"] = self._merge_series_rows(mag_rows)
        snapshot["cme_impact"] = assess_cme_impacts(
            snapshot.get("cme", []),
            wind_history=snapshot["wind_history"],
            mag_history=snapshot["mag_history"],
            kp_history=snapshot.get("kp_history", []),
            dst_history=(snapshot.get("geomagnetic") or {}).get("dst_history", []),
        )
        self.wind_page.set_data(snapshot)
        self.geomagnetic_page.set_data(snapshot)
        self.solar_indices_page.set_data({
            "f107_history": [{"time_tag": r["observed_at"], "flux": r["value"]}
                             for r in self.database.list_observations(metric="f107", since=cutoff, limit=1000)],
            "ap_history": [{"time_tag": r["observed_at"], "ap": r["value"]}
                           for r in self.database.list_observations(metric="ap", since=cutoff, limit=1000)],
            "symh_history": [{"time_tag": r["observed_at"], "symh": r["value"]}
                             for r in self.database.list_observations(metric="symh", since=(datetime.now(timezone.utc) - timedelta(hours=6)).isoformat(), limit=1000)],
        })
        self.aurora_page.set_data(snapshot.get("aurora"), snapshot.get("aurora_error"))
        self.aurora_page.set_conditions(
            snapshot.get("aurora_conditions"), snapshot.get("aurora_conditions_error")
        )
        self.cme_page.set_events(snapshot.get("cme", []), snapshot.get("cme_error"))
        self.cme_page.set_event_timeline(
            build_event_timeline(snapshot.get("flare_events", []), snapshot.get("cme", [])),
            snapshot.get("cme_error"),
        )
        self.cme_page.set_impact_assessment(snapshot.get("cme_impact", []))
        self.cme_page.set_lasco_images(snapshot.get("lasco", {}), snapshot.get("lasco_error"))
        self.history_page.refresh()
        self.analytics_page.refresh()
        self.analytics_page.update_assessment(snapshot)
        self.analytics_page.update_forecast(snapshot)
        archived_fallback_count = 0
        archive_cutoff = (datetime.now(timezone.utc) - timedelta(days=7)).isoformat()
        for key, card in self.cards.items():
            metric = metrics.get(key, {})
            display_metric = metric
            if metric.get("value") is None:
                archived_rows = self.database.list_observations(
                    metric=key, since=archive_cutoff, limit=10000,
                )
                if archived_rows:
                    display_metric = metric_for_display(metric, archived_rows[-1])
                    if display_metric.get("value") is not None:
                        archived_fallback_count += 1
            precision = 3 if key == "kp" else 2 if key == "xray" else 1
            card.set_metric(
                display_metric, precision=precision, scientific=(key == "xray"),
                stale_after_seconds=LIVE_METRIC_STALE_LIMITS.get(key, 1200),
            )

        events = snapshot.get("flare_events", [])
        self._show_flare_events(events, snapshot.get("active_regions", []))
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
            archive_note = (
                f"; из локального архива показано: {archived_fallback_count}"
                if archived_fallback_count else ""
            )
            self.connection_label.setText(
                f"NOAA SWPC · частичные данные ({success_count}/7 показателей); "
                f"ошибок источников: {len(errors)}{archive_note}"
            )
            self.statusBar().showMessage("Не все продукты NOAA доступны.")
        elif archived_fallback_count:
            self.connection_label.setText(
                f"NOAA SWPC · обновлено; архивные значения для {archived_fallback_count} показателей"
            )
            self.statusBar().showMessage("Часть показателей показана из локального архива.")
        else:
            self.connection_label.setText("NOAA SWPC · оперативные данные получены")
            self.statusBar().showMessage("Обновление данных завершено")
        xray = metrics.get("xray", {}).get("value")
        self.flare_label.setText(f"Класс текущего рентгеновского потока: {flare_class(xray)}")
        fetched = snapshot.get("fetched_at")
        self.updated_label.setText(f"Время получения ответа: {fetched or 'неизвестно'}")
        if errors:
            self.statusBar().showMessage("Ошибки: " + "; ".join(errors.values())[:300])
        self._notify(snapshot)

    def _show_error(self, message: str) -> None:
        detail = message.strip() or "Причина не сообщена."
        logger.error("Ошибка обновления обзора: %s", detail)
        self.connection_label.setText(
            "NOAA SWPC · сеть недоступна; отображаются последние локальные данные"
        )
        self.connection_label.setToolTip(
            "Оперативное обновление не удалось. На экране остаются архивные измерения.\\n" + detail
        )
        self.statusBar().showMessage("Сеть недоступна · используется локальный архив: " + detail[:350])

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
        if hasattr(self, "historical_archive_page"):
            archive_worker = self.historical_archive_page.worker
            if archive_worker is not None and archive_worker.isRunning():
                archive_worker.cancel()
                archive_worker.wait(35_000)
        super().closeEvent(event)
