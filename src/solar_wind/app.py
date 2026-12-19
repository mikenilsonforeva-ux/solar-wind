"""Точка входа приложения Solar Wind."""

from __future__ import annotations

import logging
import sys

from PySide6.QtWidgets import QApplication

from solar_wind.config import app_data_dir
from solar_wind.data.database import Database
from solar_wind.ui.main_window import MainWindow


def main() -> int:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
    application = QApplication(sys.argv)
    application.setApplicationName("Solar Wind")
    application.setOrganizationName("Solar Wind")
    application.setApplicationVersion("0.4.0")

    data_dir = app_data_dir()
    data_dir.mkdir(parents=True, exist_ok=True)
    database = Database(data_dir / "solar_wind.sqlite3")
    database.initialize()

    window = MainWindow(database)
    window.show()
    return application.exec()


if __name__ == "__main__":
    raise SystemExit(main())
