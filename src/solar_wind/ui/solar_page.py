"""Просмотр актуальных снимков SDO и активных областей NOAA."""

from __future__ import annotations

from datetime import date, datetime, timedelta, timezone

import httpx
from PySide6.QtCore import QThread, QTimer, Qt, Signal
from PySide6.QtGui import QColor, QImage, QPainter, QPen, QPixmap
from PySide6.QtWidgets import (
    QComboBox, QFrame, QHBoxLayout, QLabel, QPushButton,
    QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget, QSplitter, QSlider,
)

from solar_wind.analysis.aia_features import detect_aia304_candidates
from solar_wind.analysis.solar_geometry import scale_solar_disk_geometry
from solar_wind.data.image_archive import list_images, load_latest_image, save_image
from solar_wind.data.providers.helioviewer import fetch_aia304_image
from solar_wind.data.providers.hmi import fetch_hmi_magnetogram
from solar_wind.ui.solar_globe import SolarGlobe


CHANNELS = {
    "AIA 171 Å — корона": "0171",
    "AIA 193 Å — корона": "0193",
    "AIA 304 Å — хромосфера": "0304",
    "AIA 211 Å — корона": "0211",
}


class _ResizableImageLabel(QLabel):
    """Сообщает после изменения фактического размера области изображения."""

    resized = Signal()

    def resizeEvent(self, event) -> None:  # noqa: N802 - Qt API
        super().resizeEvent(event)
        self.resized.emit()


class SolarImageWorker(QThread):
    completed = Signal(bytes, str, str, object)
    failed = Signal(str)

    def __init__(self, channel: str, parent=None) -> None:
        super().__init__(parent)
        self.channel = channel

    def run(self) -> None:
        try:
            if self.channel == "0304":
                result = fetch_aia304_image()
                image = QImage.fromData(result.image, "JPG")
                if image.isNull():
                    raise ValueError("Helioviewer вернул JPEG, который не удалось декодировать.")
                gray = image.convertToFormat(QImage.Format.Format_Grayscale8)
                metadata = result.metadata
                geometry = scale_solar_disk_geometry(
                    result.geometry,
                    source_width=int(metadata["width"]),
                    source_height=int(metadata["height"]),
                    target_width=gray.width(),
                    target_height=gray.height(),
                )
                stride = gray.bytesPerLine()
                raw = bytes(gray.constBits())
                pixels = b"".join(
                    raw[row * stride:row * stride + gray.width()]
                    for row in range(gray.height())
                )
                detected = detect_aia304_candidates(
                    pixels, gray.width(), gray.height(),
                    center_x=geometry.center_x,
                    center_y=geometry.center_y,
                    radius=geometry.radius,
                )
                analysis = {
                    "image_id": result.image_id,
                    "observed_at": result.observed_at,
                    "width": gray.width(),
                    "height": gray.height(),
                    "prominences": detected.prominences,
                    "filaments": detected.filaments,
                    "geometry_source": geometry.source,
                }
                self.completed.emit(
                    result.image, result.observed_at, self.channel, analysis
                )
                return

            url = (
                "https://sdo.gsfc.nasa.gov/assets/img/latest/"
                f"latest_1024_{self.channel}.jpg"
            )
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
                self.completed.emit(response.content, stamp, self.channel, None)
        except Exception as exc:
            self.failed.emit(str(exc))


class HMIMagnetogramWorker(QThread):
    completed = Signal(bytes, str)
    failed = Signal(str)

    def run(self) -> None:
        try:
            result = fetch_hmi_magnetogram()
            self.completed.emit(
                result.image,
                result.observed_at.strftime("%Y-%m-%d %H:%M:%S UTC"),
            )
        except Exception as exc:
            self.failed.emit(str(exc))


class SolarPage(QWidget):
    """Отдельная страница солнечных наблюдений."""

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.image_worker: SolarImageWorker | None = None
        self.hmi_worker: HMIMagnetogramWorker | None = None
        self.hmi_pixmap = QPixmap()
        self.current_pixmap = QPixmap()
        self.current_candidates = ()
        self.current_image_size = (0, 0)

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

        image_title = QLabel("Реальное наблюдение SDO / AIA")
        image_title.setObjectName("sectionTitle")
        image_layout.addWidget(image_title)

        self.image_label = _ResizableImageLabel("Загрузка снимка SDO…")
        self.image_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.image_label.resized.connect(self._fit_image)
        self.image_label.setMinimumSize(300, 280)
        self.image_label.setObjectName("solarImage")
        image_layout.addWidget(self.image_label, 1)

        self.image_info = QLabel(
            "Источник: NASA SDO / AIA · снимок загружается"
        )
        self.image_info.setObjectName("muted")
        self.image_info.setWordWrap(True)
        image_layout.addWidget(self.image_info)

        self.feature_summary = QLabel(
            "Экспериментальный анализ AIA 304 будет выполнен при загрузке канала."
        )
        self.feature_summary.setObjectName("muted")
        self.feature_summary.setWordWrap(True)
        image_layout.addWidget(self.feature_summary)

        archive_controls = QHBoxLayout()
        self.archive_status = QLabel("Архив: кадров пока нет")
        self.archive_status.setObjectName("muted")
        archive_controls.addWidget(self.archive_status, 1)
        self.archive_slider = QSlider(Qt.Orientation.Horizontal)
        self.archive_slider.setRange(0, 0)
        self.archive_slider.setEnabled(False)
        self.archive_slider.setToolTip("Выбор кадра в локальном архиве: от нового к старому")
        self.archive_slider.valueChanged.connect(self._show_archive_frame)
        archive_controls.addWidget(self.archive_slider, 2)
        self.archive_play_button = QPushButton("▶ Анимация")
        self.archive_play_button.setEnabled(False)
        self.archive_play_button.clicked.connect(self._toggle_archive_playback)
        archive_controls.addWidget(self.archive_play_button)
        image_layout.addLayout(archive_controls)
        self.archive_timer = QTimer(self)
        self.archive_timer.setInterval(1000)
        self.archive_timer.timeout.connect(self._advance_archive_frame)

        visual_splitter.addWidget(self.image_frame)
        visual_splitter.setStretchFactor(0, 1)
        visual_splitter.setStretchFactor(1, 1)
        visual_splitter.setSizes([520, 520])
        layout.addWidget(visual_splitter, 3)


        hmi_panel = QFrame()
        hmi_panel.setFrameShape(QFrame.Shape.StyledPanel)
        hmi_layout = QVBoxLayout(hmi_panel)
        hmi_header = QHBoxLayout()
        hmi_title = QLabel("Магнитное поле фотосферы · SDO / HMI")
        hmi_title.setObjectName("sectionTitle")
        hmi_header.addWidget(hmi_title)
        hmi_header.addStretch()
        self.hmi_refresh_button = QPushButton("Обновить магнитограмму")
        self.hmi_refresh_button.clicked.connect(self.refresh_hmi_magnetogram)
        hmi_header.addWidget(self.hmi_refresh_button)
        hmi_layout.addLayout(hmi_header)
        self.hmi_image_label = _ResizableImageLabel(
            "Нажмите «Обновить магнитограмму» для загрузки данных HMI."
        )
        self.hmi_image_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.hmi_image_label.resized.connect(self._fit_hmi_image)
        self.hmi_image_label.setMinimumHeight(220)
        self.hmi_image_label.setObjectName("solarImage")
        hmi_layout.addWidget(self.hmi_image_label)
        self.hmi_info = QLabel("Источник: JSOC / Stanford · оперативная обзорная магнитограмма HMI")
        self.hmi_info.setObjectName("muted")
        self.hmi_info.setWordWrap(True)
        hmi_layout.addWidget(self.hmi_info)
        layout.addWidget(hmi_panel)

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

        self.region_table = QTableWidget(0, 9)
        self.region_table.setHorizontalHeaderLabels([
            "NOAA", "NASA DONKI", "Широта", "Положение / CMD",
            "Carrington Lo", "Площадь", "Пятна", "Класс пятен",
            "Магнитный класс",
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
            "как долгота от центра диска. Ежедневный SRS не содержит "
            "вероятностей вспышек для каждой области. Снимок SDO показывает наблюдаемый "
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


    def refresh_hmi_magnetogram(self) -> None:
        if self.hmi_worker is not None and self.hmi_worker.isRunning():
            return
        self.hmi_refresh_button.setEnabled(False)
        if self.hmi_pixmap.isNull():
            self.hmi_image_label.setText("Загрузка магнитограммы HMI…")
        self.hmi_worker = HMIMagnetogramWorker(self)
        self.hmi_worker.completed.connect(self._show_hmi_magnetogram)
        self.hmi_worker.failed.connect(self._hmi_magnetogram_failed)
        self.hmi_worker.finished.connect(self._hmi_worker_finished)
        self.hmi_worker.start()

    def _show_hmi_magnetogram(self, data: bytes, observed_at: str) -> None:
        pixmap = QPixmap()
        if not pixmap.loadFromData(data, "GIF"):
            self._hmi_magnetogram_failed("Не удалось декодировать GIF-магнитограмму.")
            return
        self.hmi_pixmap = pixmap
        self._fit_hmi_image()
        self.hmi_info.setText(
            f"Наблюдение: {observed_at} · SDO/HMI, продольная составляющая "
            "магнитного поля фотосферы · обзорное GIF-изображение JSOC"
        )

    def _hmi_magnetogram_failed(self, message: str) -> None:
        if self.hmi_pixmap.isNull():
            self.hmi_image_label.setText("Магнитограмма HMI недоступна")
        self.hmi_info.setText(f"Ошибка загрузки HMI: {message[:350]}")

    def _hmi_worker_finished(self) -> None:
        if self.hmi_worker is not None:
            self.hmi_worker.deleteLater()
        self.hmi_worker = None
        self.hmi_refresh_button.setEnabled(True)

    def _fit_hmi_image(self) -> None:
        if self.hmi_pixmap.isNull():
            return
        self.hmi_image_label.setPixmap(self.hmi_pixmap.scaled(
            self.hmi_image_label.size(),
            Qt.AspectRatioMode.KeepAspectRatio,
            Qt.TransformationMode.SmoothTransformation,
        ))

    def refresh_image(self, *_args) -> None:
        if self.image_worker is not None and self.image_worker.isRunning():
            return
        self.archive_timer.stop()
        self.archive_play_button.setText("▶ Анимация")

        label = self.channel_box.currentText()
        channel = CHANNELS[label]
        has_cached_image = self._show_cached_image(channel)
        self._refresh_archive_frames(select_latest=True)
        self.refresh_button.setEnabled(False)
        if not has_cached_image:
            self.image_label.setText("Загрузка снимка SDO / Helioviewer…")

        self.image_worker = SolarImageWorker(channel, self)
        self.image_worker.completed.connect(self._show_image)
        self.image_worker.failed.connect(self._image_failed)
        self.image_worker.finished.connect(self._image_finished)
        self.image_worker.start()

    def _show_image(
        self, data: bytes, modified: str, channel: str, analysis: dict | None
    ) -> None:
        pixmap = QPixmap()
        if not pixmap.loadFromData(data, "JPG"):
            self._image_failed("Не удалось декодировать JPEG-изображение.")
            return

        try:
            save_image(channel, data, modified)
        except (OSError, ValueError) as exc:
            self.image_info.setText(f"Снимок получен, но не сохранён в архив: {exc}")
        self.current_pixmap = pixmap
        self.current_image_size = (pixmap.width(), pixmap.height())
        self.current_candidates = ()
        received = datetime.now(timezone.utc).isoformat(timespec="seconds")
        if analysis is not None:
            self.current_candidates = (
                tuple(analysis["prominences"]) + tuple(analysis["filaments"])
            )
            self.image_info.setText(
                f"Helioviewer / SDO AIA 304 Å · кадр #{analysis['image_id']} · "
                f"наблюдение: {analysis['observed_at']} UTC · "
                f"получено: {received}"
            )
            self.feature_summary.setText(
                f"Экспериментальные кандидаты: яркие вне диска — "
                f"{len(analysis['prominences'])}; тёмные на диске — "
                f"{len(analysis['filaments'])}. "
                "Это контрастные области, не подтверждённая классификация "
                "протуберанцев и филаментов."
            )
        else:
            stamp = modified or "время файла не предоставлено сервером"
            self.image_info.setText(
                f"NASA SDO / AIA · канал {channel} · Last-Modified: {stamp} · "
                f"получено приложением: {received} UTC"
            )
            self.feature_summary.setText(
                "Экспериментальный анализ структур включён только для AIA 304 Å."
            )
        self._fit_image()
        self._refresh_archive_frames(select_latest=True, display_frame=False)

    def _show_cached_image(self, channel: str) -> bool:
        """Мгновенно показывает последний локальный кадр до сетевого обновления."""
        try:
            cached = load_latest_image(channel)
        except (OSError, ValueError):
            cached = None
        if cached is None:
            self.current_pixmap = QPixmap()
            self.current_candidates = ()
            self.current_image_size = (0, 0)
            return False
        pixmap = QPixmap()
        if not pixmap.loadFromData(cached["data"], "JPG"):
            return False
        self.current_pixmap = pixmap
        self.current_image_size = (pixmap.width(), pixmap.height())
        self.current_candidates = ()
        saved_at = cached.get("saved_at") or "время сохранения неизвестно"
        stamp = cached.get("modified") or "время наблюдения не предоставлено"
        self.image_info.setText(
            f"Локальный архив · AIA {channel} · Last-Modified: {stamp} · "
            f"сохранено: {saved_at} UTC · ожидается обновление"
        )
        self.feature_summary.setText(
            "Показан последний сохранённый кадр. После загрузки нового снимка "
            "он автоматически заменит архивный; анализ для архивного кадра "
            "не пересчитывается."
        )
        self._fit_image()
        self._refresh_archive_frames(select_latest=True)
        return True

    def _refresh_archive_frames(
        self, select_latest: bool = True, display_frame: bool = True
    ) -> None:
        """Обновляет шкалу времени и загружает список кадров выбранного канала."""
        channel = CHANNELS[self.channel_box.currentText()]
        try:
            self.archive_frames = list_images(channel)
        except (OSError, ValueError):
            self.archive_frames = []
        maximum = max(0, len(self.archive_frames) - 1)
        self.archive_slider.blockSignals(True)
        self.archive_slider.setRange(0, maximum)
        if select_latest:
            self.archive_slider.setValue(0)
        else:
            self.archive_slider.setValue(min(self.archive_slider.value(), maximum))
        self.archive_slider.blockSignals(False)
        has_sequence = len(self.archive_frames) > 1
        self.archive_slider.setEnabled(has_sequence)
        self.archive_play_button.setEnabled(has_sequence)
        if not self.archive_frames:
            self.archive_status.setText("Архив: кадров пока нет")
            return
        if display_frame:
            self._show_archive_frame(self.archive_slider.value())
        else:
            self.archive_status.setText(
                f"В архиве {len(self.archive_frames)} кадров · выберите кадр на шкале"
            )

    def _show_archive_frame(self, index: int) -> None:
        if not self.archive_frames or not 0 <= index < len(self.archive_frames):
            return
        frame = self.archive_frames[index]
        pixmap = QPixmap()
        if not pixmap.loadFromData(frame["data"], "JPG"):
            self.archive_status.setText("Архивный кадр не удалось декодировать")
            return
        self.current_pixmap = pixmap
        self.current_image_size = (pixmap.width(), pixmap.height())
        self.current_candidates = ()
        saved_at = frame.get("saved_at") or "время сохранения неизвестно"
        observed_at = frame.get("modified") or "время наблюдения не предоставлено"
        self.archive_status.setText(
            f"Архивный кадр {index + 1}/{len(self.archive_frames)} · сохранён {saved_at}"
        )
        self.image_info.setText(
            f"Исторический кадр локального архива · Last-Modified: {observed_at} · "
            f"сохранён: {saved_at} UTC"
        )
        self.feature_summary.setText(
            "Выбран сохранённый кадр. Автоматический анализ архивных кадров пока не выполняется."
        )
        self._fit_image()

    def _toggle_archive_playback(self) -> None:
        if self.archive_timer.isActive():
            self.archive_timer.stop()
            self.archive_play_button.setText("▶ Анимация")
            return
        if len(self.archive_frames) < 2:
            return
        self.archive_slider.setValue(self.archive_slider.maximum())
        self.archive_play_button.setText("Ⅱ Пауза")
        self.archive_timer.start()

    def _advance_archive_frame(self) -> None:
        current = self.archive_slider.value()
        self.archive_slider.setValue(
            self.archive_slider.maximum() if current <= 0 else current - 1
        )

    def _fit_image(self) -> None:
        if self.current_pixmap.isNull():
            return
        target = self.image_label.size()
        scaled = self.current_pixmap.scaled(
            target,
            Qt.AspectRatioMode.KeepAspectRatio,
            Qt.TransformationMode.SmoothTransformation,
        )
        if self.current_candidates and self.current_image_size[0] > 0:
            painter = QPainter(scaled)
            painter.setRenderHint(QPainter.RenderHint.Antialiasing)
            for candidate in self.current_candidates:
                color = (
                    QColor(255, 190, 60)
                    if candidate.kind == "prominence_candidate"
                    else QColor(70, 220, 230)
                )
                painter.setPen(QPen(color, 2))
                sx = scaled.width() / self.current_image_size[0]
                sy = scaled.height() / self.current_image_size[1]
                painter.drawRect(
                    round(candidate.x * sx),
                    round(candidate.y * sy),
                    max(2, round(candidate.width * sx)),
                    max(2, round(candidate.height * sy)),
                )
            painter.end()
        self.image_label.setPixmap(scaled)

    def resizeEvent(self, event) -> None:  # noqa: N802 - Qt API
        super().resizeEvent(event)
        self._fit_image()
        self._fit_hmi_image()

    def _image_failed(self, message: str) -> None:
        if not self.current_pixmap.isNull():
            self.image_info.setText(
                f"Не удалось обновить снимок: {message[:300]} · "
                "показан последний кадр из локального архива."
            )
            self.feature_summary.setText(
                "Сетевое обновление не удалось. Архивный снимок оставлен на экране."
            )
            return
        self.image_label.setText("Снимок недоступен")
        self.image_info.setText(f"Ошибка загрузки снимка: {message[:400]}")
        self.feature_summary.setText("Анализ недоступен: снимок или метаданные не получены.")
        self.current_candidates = ()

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
            if begin is not None and now - begin <= timedelta(hours=24) and begin <= now:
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
            ]
            for column, value in enumerate(values):
                item = QTableWidgetItem(str(value))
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
