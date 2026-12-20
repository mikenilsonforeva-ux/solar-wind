"""NOAA OVATION aurora forecast and local observing conditions."""
from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QAbstractItemView,
    QGroupBox,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from solar_wind.analysis.freshness import (
    OVATION_STALE_AFTER_SECONDS,
    describe_age,
    format_utc,
)
from solar_wind.config import (
    DEFAULT_OBSERVING_LOCATION,
    load_observing_location,
    save_observing_location,
)


class AuroraPage(QWidget):
    def __init__(self) -> None:
        super().__init__()
        layout = QVBoxLayout(self)
        title = QLabel("Полярные сияния · NOAA OVATION")
        title.setObjectName("pageTitle")
        layout.addWidget(title)
        self.summary = QLabel("Ожидание прогноза NOAA…")
        self.summary.setWordWrap(True)
        self.summary.setObjectName("flareLabel")
        layout.addWidget(self.summary)
        self.local_node = QLabel("")
        self.local_node.setWordWrap(True)
        self.local_node.setObjectName("flareLabel")
        layout.addWidget(self.local_node)
        self.status = QLabel("Модельный продукт, не фактическое наблюдение сияния.")
        self.status.setObjectName("muted")
        self.status.setWordWrap(True)
        layout.addWidget(self.status)

        location_box = QGroupBox("Место наблюдения")
        location_layout = QVBoxLayout(location_box)
        self.location_name = QLineEdit()
        self.location_name.setPlaceholderText("Название места")
        self.location_name.setAccessibleName("Название места наблюдения")
        self.latitude = QLineEdit()
        self.latitude.setPlaceholderText("Широта: −90…90")
        self.latitude.setAccessibleName("Широта, градусы")
        self.latitude.setMaximumWidth(150)
        self.longitude = QLineEdit()
        self.longitude.setPlaceholderText("Долгота: −180…180")
        self.longitude.setAccessibleName("Долгота, градусы")
        self.longitude.setMaximumWidth(150)
        fields = QHBoxLayout()
        for caption, widget, stretch in (
            ("Название", self.location_name, 1),
            ("Широта, °", self.latitude, 0),
            ("Долгота, °", self.longitude, 0),
        ):
            fields.addWidget(QLabel(caption))
            fields.addWidget(widget, stretch)
        location_layout.addLayout(fields)
        location_actions = QHBoxLayout()
        self.save_location_button = QPushButton("Сохранить место")
        self.reset_location_button = QPushButton("Москва (по умолчанию)")
        self.location_status = QLabel("")
        self.location_status.setWordWrap(True)
        self.location_status.setObjectName("muted")
        location_actions.addWidget(self.save_location_button)
        location_actions.addWidget(self.reset_location_button)
        location_actions.addWidget(self.location_status, 1)
        location_layout.addLayout(location_actions)
        layout.addWidget(location_box)
        self.save_location_button.clicked.connect(self._save_location)
        self.reset_location_button.clicked.connect(self._reset_location)
        self._load_location_fields()

        self.conditions = QLabel("Местные условия наблюдения: ожидание прогноза облачности…")
        self.conditions.setWordWrap(True)
        self.conditions.setObjectName("flareLabel")
        layout.addWidget(self.conditions)
        self.conditions_meta = QLabel(
            "Облачность и высота Солнца показываются отдельно от вероятности NOAA; "
            "не рассчитывается неподтверждённая вероятность видимости сияния."
        )
        self.conditions_meta.setWordWrap(True)
        self.conditions_meta.setObjectName("muted")
        layout.addWidget(self.conditions_meta)
        table_title = QLabel("Узлы сетки с наибольшей вероятностью · северное полушарие")
        table_title.setObjectName("sectionTitle")
        layout.addWidget(table_title)
        self.table = QTableWidget(0, 3)
        self.table.setHorizontalHeaderLabels(["Широта, °", "Долгота, °", "Вероятность, %"])
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setAlternatingRowColors(True)
        self.table.verticalHeader().setVisible(False)
        self.table.verticalHeader().setDefaultSectionSize(26)
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        layout.addWidget(self.table, 1)
        note = QLabel(
            "OVATION Prime — краткосрочная модель NOAA SWPC на основе солнечного ветра "
            "у L1; горизонт обычно около 30–90 минут. Проценты относятся к модельной "
            "вероятности сияния в узлах глобальной сетки, а не к гарантии видимости "
            "из конкретного города. Облачность, засветка, сумерки и горизонт здесь не учтены. "
            "Координаты сетки приведены в географических широте/долготе; северное полушарие."
        )
        note.setWordWrap(True)
        note.setObjectName("muted")
        layout.addWidget(note)

    def _load_location_fields(self) -> None:
        location = load_observing_location()
        self.location_name.setText(location["name"])
        self.latitude.setText(str(location["latitude"]))
        self.longitude.setText(str(location["longitude"]))

    def _save_location(self) -> None:
        try:
            location = save_observing_location({
                "name": self.location_name.text(),
                "latitude": self.latitude.text().replace(",", "."),
                "longitude": self.longitude.text().replace(",", "."),
            })
        except (OSError, ValueError) as exc:
            self.location_status.setText(f"Не сохранено: {exc}")
            return
        self.location_name.setText(location["name"])
        self.latitude.setText(str(location["latitude"]))
        self.longitude.setText(str(location["longitude"]))
        self.location_status.setText("Сохранено. Новые координаты применятся при следующем обновлении.")

    def _reset_location(self) -> None:
        self.location_name.setText(DEFAULT_OBSERVING_LOCATION["name"])
        self.latitude.setText(str(DEFAULT_OBSERVING_LOCATION["latitude"]))
        self.longitude.setText(str(DEFAULT_OBSERVING_LOCATION["longitude"]))
        self._save_location()

    def set_conditions(self, data: dict | None, error: str | None = None) -> None:
        if not data:
            self.conditions.setText("Местные условия наблюдения недоступны.")
            self.conditions_meta.setText(error or "Нет проверенного прогноза облачности.")
            return
        cloud = data.get("cloud_cover_percent")
        cloud_text = f"{cloud:.0f}%" if isinstance(cloud, (int, float)) else "нет данных"
        elevation = data.get("solar_elevation_degrees")
        elevation_text = f"{elevation:.1f}°" if isinstance(elevation, (int, float)) else "—"
        self.conditions.setText(
            f"{data.get('location', 'Место наблюдения')} · "
            f"облачность: {cloud_text} · Солнце: {elevation_text} "
            f"({data.get('darkness', 'состояние неизвестно')})"
        )
        self.conditions_meta.setText(
            f"Облачность на {format_utc(data.get('forecast_time'))} · "
            f"получено: {format_utc(data.get('retrieved_at'))} · "
            f"координаты: {data.get('latitude')}, {data.get('longitude')} · "
            f"Open-Meteo; ближайший почасовой срок отличается от целевого на "
            f"{data.get('time_offset_minutes', '—')} мин."
            + (f" · предупреждение: {error}" if error else "")
        )

    def set_data(self, data: dict | None, error: str | None = None) -> None:
        if not data:
            self.summary.setText("Прогноз сияния NOAA недоступен.")
            self.local_node.setText("")
            self.status.setText(error or "Нет проверенных данных OVATION.")
            self.table.setRowCount(0)
            return
        maximum = data.get("northern_max_probability")
        maximum_text = f"{maximum:.1f}%" if isinstance(maximum, (int, float)) else "нет данных"
        self.summary.setText(
            f"Северное полушарие · максимум в сетке: {maximum_text} · "
            f"активных узлов: {data.get('northern_active_count', 0)}"
        )
        node = data.get("local_node")
        if isinstance(node, dict) and isinstance(node.get("probability"), (int, float)):
            self.local_node.setText(
                f"Ближайший узел сетки к месту наблюдения "
                f"({node['latitude']:.0f}°, {node['longitude']:.0f}°; ~{node['distance_km']} км): "
                f"модельная вероятность сияния {node['probability']:.0f}% — "
                "это не вероятность увидеть сияние из города."
            )
        else:
            self.local_node.setText("")
        age = describe_age(
            data.get("observation_time"), OVATION_STALE_AFTER_SECONDS, assume_utc=True
        )
        self.status.setText(
            f"Возраст наблюдений модели: {age} · "
            f"время наблюдений модели: {format_utc(data.get('observation_time'))} · "
            f"прогноз действителен: {format_utc(data.get('forecast_time'))} · "
            f"получено: {format_utc(data.get('retrieved_at'))} · "
            f"узлов сетки: {data.get('point_count', 0)}"
            + (f" · предупреждение: {error}" if error else "")
        )
        points = data.get("northern_points", [])
        self.table.setRowCount(len(points))
        for index, point in enumerate(points):
            values = (
                f"{point['latitude']:.1f}",
                f"{point['longitude']:.1f}",
                f"{point['probability']:.1f}",
            )
            for column, value in enumerate(values):
                item = QTableWidgetItem(value)
                item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
                self.table.setItem(index, column, item)
