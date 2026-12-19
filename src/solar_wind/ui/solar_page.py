"""Просмотр актуальных снимков SDO и активных областей NOAA."""

from __future__ import annotations

from datetime import date, datetime, timezone

import httpx
from PySide6.QtCore import QThread, Qt, Signal
from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import (
    QComboBox, QFrame, QHBoxLayout, QLabel, QPushButton,
    QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget, QSplitter,
)

from solar_wind.ui.solar_globe import SolarGlobe


CHANNELS = {
    "AIA 171 Å — корона": "0171",
    "AIA 193 Å — корона": "0193",
    "AIA 304 Å — хромосфера": "0304",
    "AIA 211 Å — корона": "0211",
}


class SolarImageWorker(QThread):
    completed = Signal(bytes, str, str)
    failed = Signal(str)

    def __init__(self, channel: str, parent=None) -> None:
        super().__init__(parent)
        self.channel = channel

    def run(self) -> None:
        url = (
            "https://sdo.gsfc.nasa.gov/assets/img/latest/"
            f"latest_1024_{self.channel}.jpg"
        )
        try:
            with httpx.Client(
                timeout=30.0,
                follow_redirects=True,
                headers={"User-Agent": "SolarWind/0.4"},
            ) as client:
                response = client.get(url)
                response.raise_for_status()
                content_type = response.headers.get("content-type", "")
                if "image" not in content_type.lower():
                    raise ValueError(
                        f"SDO вернул неожиданный тип содержимого: {content_type}"
                    )
                stamp = response.headers.get("last-modified", "")
                self.completed.emit(response.content, stamp, self.channel)
        except Exception as exc:
            self.failed.emit(str(exc))


class SolarPage(QWidget):
    """Отдельная страница солнечных наблюдений."""

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.image_worker: SolarImageWorker | None = None
        self.current_pixmap = QPixmap()

        layout = QVBoxLayout(self)

        heading = QLabel("Солнце · наблюдения NASA Solar Dynamics Observatory")
        heading.setObjectName("pageTitle")
        layout.addWidget(heading)

        controls = QHBoxLayout()
        self.channel_box = QComboBox()
        self.channel_box.addItems(CHANNELS.keys())
        self.channel_box.currentIndexChanged.connect(self.refresh_image)
        controls.addWidget(QLabel("Канал:"))
        controls.addWidget(self.channel_box)

        self.refresh_button = QPushButton("Загрузить снимок")
        self.refresh_button.clicked.connect(self.refresh_image)
        controls.addWidget(self.refresh_button)
        controls.addStretch()
        layout.addLayout(controls)

        visual_splitter = QSplitter(Qt.Orientation.Horizontal)

        globe_panel = QFrame()
        globe_layout = QVBoxLayout(globe_panel)
        globe_title = QLabel("3D-модель Солнца · вращение мышью, масштаб колесом")
        globe_title.setObjectName("sectionTitle")
        globe_layout.addWidget(globe_title)

        self.globe = SolarGlobe()
        self.globe.setMinimumSize(340, 340)
        globe_layout.addWidget(self.globe, 1)
        visual_splitter.addWidget(globe_panel)

        self.image_frame = QFrame()
        self.image_frame.setFrameShape(QFrame.Shape.StyledPanel)
        image_layout = QVBoxLayout(self.image_frame)

        image_title = QLabel("Реальное наблюдение NASA SDO / AIA")
        image_title.setObjectName("sectionTitle")
        image_layout.addWidget(image_title)

        self.image_label = QLabel("Загрузка снимка SDO…")
        self.image_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.image_label.setMinimumSize(300, 280)
        self.image_label.setObjectName("solarImage")
        image_layout.addWidget(self.image_label, 1)

        self.image_info = QLabel(
            "Источник: NASA SDO / AIA · снимок загружается"
        )
        self.image_info.setObjectName("muted")
        self.image_info.setWordWrap(True)
        image_layout.addWidget(self.image_info)

        visual_splitter.addWidget(self.image_frame)
        visual_splitter.setStretchFactor(0, 1)
        visual_splitter.setStretchFactor(1, 1)
        visual_splitter.setSizes([520, 520])
        layout.addWidget(visual_splitter, 3)

        self.flare_heading = QLabel("Рентгеновская активность GOES")
        self.flare_heading.setObjectName("sectionTitle")
        layout.addWidget(self.flare_heading)

        self.flare_summary = QLabel(
            "Ожидание семидневного каталога вспышек GOES…"
        )
        self.flare_summary.setObjectName("flareSummary")
        self.flare_summary.setWordWrap(True)
        layout.addWidget(self.flare_summary)

        self.region_heading = QLabel("Активные области NOAA SWPC")
        self.region_heading.setObjectName("sectionTitle")
        layout.addWidget(self.region_heading)

        self.region_status = QLabel("Ожидание данных NOAA…")
        self.region_status.setObjectName("muted")
        layout.addWidget(self.region_status)

        self.region_table = QTableWidget(0, 10)
        self.region_table.setHorizontalHeaderLabels([
            "NOAA", "NASA DONKI", "Широта", "Положение / CMD",
            "Carrington Lo", "Площадь", "Пятна", "Класс пятен",
            "Магнитный класс", "Вероятность M/X",
        ])
        self.region_table.setEditTriggers(
            QTableWidget.EditTrigger.NoEditTriggers
        )
        self.region_table.setSelectionBehavior(
            QTableWidget.SelectionBehavior.SelectRows
        )
        self.region_table.setAlternatingRowColors(True)
        self.region_table.verticalHeader().setVisible(False)
        self.region_table.horizontalHeader().setStretchLastSection(True)
        self.region_table.horizontalHeader().setMinimumSectionSize(75)
        layout.addWidget(self.region_table, 2)

        note = QLabel(
            "Фотосфера, грануляция и корональные дуги в 3D-модели "
            "анимированы художественно и не являются реконструкцией "
            "измеренного магнитного поля. Бирюзовые метки — активные области "
            "NOAA по координатам CMD; Carrington longitude не используется "
            "как долгота от центра диска. Снимок SDO показывает наблюдаемый "
            "диск, а не обратную сторону Солнца."
        )
        note.setWordWrap(True)
        note.setObjectName("muted")
        layout.addWidget(note)

        self.setStyleSheet("""
            QLabel#pageTitle { font-size: 21px; font-weight: 650; padding: 8px 0; }
            QLabel#sectionTitle { font-size: 16px; font-weight: 600; padding-top: 8px; }
            QLabel#flareSummary { background: palette(alternate-base); border-radius: 6px;
                                  padding: 9px; }
            QLabel#muted { color: palette(mid); font-size: 10px; }
            QLabel#solarImage { background: #080b12; color: #cbd5e1; }
            QFrame { border-radius: 6px; }
            QPushButton { padding: 7px 12px; }
        """)

        self.refresh_image()

    def refresh_image(self, *_args) -> None:
        if self.image_worker is not None and self.image_worker.isRunning():
            return

        label = self.channel_box.currentText()
        channel = CHANNELS[label]
        self.refresh_button.setEnabled(False)
        self.image_label.setText("Загрузка снимка NASA SDO…")

        self.image_worker = SolarImageWorker(channel, self)
        self.image_worker.completed.connect(self._show_image)
        self.image_worker.failed.connect(self._image_failed)
        self.image_worker.finished.connect(self._image_finished)
        self.image_worker.start()

    def _show_image(self, data: bytes, modified: str, channel: str) -> None:
        pixmap = QPixmap()
        if not pixmap.loadFromData(data, "JPG"):
            self._image_failed("Не удалось декодировать JPEG-изображение.")
            return

        self.current_pixmap = pixmap
        self._fit_image()
        received = datetime.now(timezone.utc).isoformat(timespec="seconds")
        stamp = modified or "время файла не предоставлено сервером"
        self.image_info.setText(
            f"NASA SDO / AIA · канал {channel} · Last-Modified: {stamp} · "
            f"получено приложением: {received} UTC"
        )

    def _fit_image(self) -> None:
        if self.current_pixmap.isNull():
            return
        target = self.image_label.size()
        self.image_label.setPixmap(
            self.current_pixmap.scaled(
                target,
                Qt.AspectRatioMode.KeepAspectRatio,
                Qt.TransformationMode.SmoothTransformation,
            )
        )

    def resizeEvent(self, event) -> None:  # noqa: N802 - Qt API
        super().resizeEvent(event)
        self._fit_image()

    def _image_failed(self, message: str) -> None:
        self.image_label.setText("Снимок недоступен")
        self.image_info.setText(f"Ошибка загрузки SDO: {message[:400]}")

    def _image_finished(self) -> None:
        if self.image_worker is not None:
            self.image_worker.deleteLater()
        self.image_worker = None
        self.refresh_button.setEnabled(True)

    @staticmethod
    def _parse_utc(value: str | None) -> datetime | None:
        if not isinstance(value, str) or not value:
            return None
        try:
            parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
        except ValueError:
            return None
        if parsed.tzinfo is None:
            parsed = parsed.replace(tzinfo=timezone.utc)
        return parsed.astimezone(timezone.utc)

    def set_flare_events(
        self, events: list[dict], error: str | None = None
    ) -> None:
        if error:
            self.flare_summary.setText(
                f"Каталог GOES временно недоступен: {error[:250]}"
            )
            return

        now = datetime.now(timezone.utc)
        recent_events = []
        dated_events = []
        for event in events:
            begin = self._parse_utc(event.get("begin_time"))
            peak = self._parse_utc(event.get("max_time"))
            if begin is not None and now - begin <= __import__(
                "datetime"
            ).timedelta(hours=24) and begin <= now:
                recent_events.append(event)
            if peak is not None:
                dated_events.append((peak, event))

        if not dated_events:
            self.flare_summary.setText(
                "За последние 7 суток каталог GOES не содержит "
                "зарегистрированных вспышек."
            )
            return

        peak_time, latest = max(dated_events, key=lambda item: item[0])
        peak_flux = latest.get("max_xrlong")
        flux_text = (
            f"{peak_flux:.2e} Вт/м²"
            if isinstance(peak_flux, (int, float)) else "поток не указан"
        )
        peak_label = peak_time.strftime("%d.%m.%Y %H:%M UTC")
        self.flare_summary.setText(
            f"Последняя зарегистрированная вспышка: "
            f"{latest.get('max_class') or 'класс не указан'} · "
            f"максимум {peak_label} · {flux_text}. "
            f"За 24 часа: {len(recent_events)} · за 7 суток: {len(events)}. "
            "Это каталог событий, а не признак продолжающейся вспышки."
        )

    def set_regions(
        self, regions: list[dict], error: str | None = None
    ) -> None:
        if error:
            self.region_status.setText(
                f"Не удалось обновить каталог NOAA: {error[:300]}"
            )
            return

        observed_dates = []
        for region in regions:
            raw_date = region.get("observed_date")
            try:
                observed_dates.append(date.fromisoformat(raw_date))
            except (TypeError, ValueError):
                continue

        latest_date = max(observed_dates, default=None)
        age_days = (
            (datetime.now(timezone.utc).date() - latest_date).days
            if latest_date is not None else None
        )
        is_stale = age_days is None or age_days > 3

        # Не показываем исторические координаты как текущие маркеры.
        self.globe.set_regions([] if is_stale else regions)

        self.region_table.setRowCount(len(regions))
        for row_index, region in enumerate(regions):
            probability = (
                f"M: {self._fmt(region.get('m_flare_probability'))}% / "
                f"X: {self._fmt(region.get('x_flare_probability'))}%"
            )
            values = [
                region.get("region", "—"),
                region.get("nasa_region_number", "—"),
                self._fmt(region.get("latitude")),
                region.get("location", "—"),
                self._fmt(region.get("longitude")),
                self._fmt(region.get("area")),
                region.get("number_spots", "—"),
                region.get("spot_class", "—"),
                region.get("magnetic_class", "—"),
                probability,
            ]
            for column, value in enumerate(values):
                item = QTableWidgetItem(str(value))
                if column != 9:
                    item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
                self.region_table.setItem(row_index, column, item)

        if is_stale:
            date_label = latest_date.isoformat() if latest_date else "неизвестна"
            self.region_status.setText(
                f"Каталог NOAA устарел: последняя дата наблюдения {date_label}. "
                "Исторические строки оставлены в таблице, маркеры скрыты."
            )
        else:
            self.region_status.setText(
                f"Активных областей: {len(regions)} · данные на "
                f"{latest_date.isoformat()} UTC · источник: NOAA SWPC"
            )

    @staticmethod
    def _fmt(value) -> str:
        if value is None:
            return "—"
        if isinstance(value, float):
            return f"{value:.1f}"
        return str(value)
