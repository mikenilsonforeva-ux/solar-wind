"""Главное окно русскоязычной солнечной обсерватории."""

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QLabel,
    QMainWindow,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)


class MainWindow(QMainWindow):
    def __init__(self) -> None:
        super().__init__()
        self.setWindowTitle("Solar Wind — солнечная обсерватория")
        self.resize(1180, 760)
        self.setMinimumSize(900, 600)

        tabs = QTabWidget()
        tabs.addTab(self._overview_page(), "Обзор")
        tabs.addTab(self._placeholder_page("Активные области, солнечные пятна и вспышки"),
                    "Активность")
        tabs.addTab(self._placeholder_page("Скорость, плотность и магнитное поле солнечного ветра"),
                    "Солнечный ветер")
        tabs.addTab(self._placeholder_page("Kp, Ap, Dst и шкала геомагнитных бурь NOAA"),
                    "Геомагнетизм")
        tabs.addTab(self._placeholder_page("Архивы, диапазоны дат и импорт исторических рядов"),
                    "История")
        tabs.addTab(self._placeholder_page("Графики, сравнение циклов и экспорт результатов"),
                    "Аналитика")
        self.setCentralWidget(tabs)
        self.statusBar().showMessage("Готово · Источники данных подключаются на следующих этапах")

    def _overview_page(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        title = QLabel("Солнечная обсерватория")
        title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        title.setStyleSheet("font-size: 26px; font-weight: 600; padding: 24px;")
        subtitle = QLabel(
            "Единая панель наблюдений Солнца и космической погоды.\n"
            "На следующем этапе здесь появятся оперативные данные NOAA и GOES."
        )
        subtitle.setAlignment(Qt.AlignmentFlag.AlignCenter)
        subtitle.setWordWrap(True)
        subtitle.setStyleSheet("font-size: 15px; color: palette(mid); padding: 12px;")
        layout.addStretch()
        layout.addWidget(title)
        layout.addWidget(subtitle)
        layout.addStretch()
        return page

    @staticmethod
    def _placeholder_page(description: str) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        label = QLabel(description + "\n\nРаздел будет реализован в следующих этапах.")
        label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        label.setWordWrap(True)
        layout.addWidget(label)
        return page
