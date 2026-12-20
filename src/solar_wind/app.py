"""Точка входа приложения Solar Wind."""

from __future__ import annotations

import logging
import sys

from PySide6.QtWidgets import QApplication

from solar_wind.config import app_data_dir
from solar_wind.data.database import Database
from solar_wind.ui.main_window import MainWindow

logger = logging.getLogger(__name__)


def main() -> int:
    data_dir = app_data_dir()
    data_dir.mkdir(parents=True, exist_ok=True)
    log_path = data_dir / "solar-wind.log"
    logging.basicConfig(
        level=logging.DEBUG,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
        handlers=[
            logging.FileHandler(log_path, encoding="utf-8"),
            logging.StreamHandler(),
        ],
        force=True,
    )

    def log_uncaught_exception(exc_type, exc_value, exc_traceback) -> None:
        if issubclass(exc_type, KeyboardInterrupt):
            sys.__excepthook__(exc_type, exc_value, exc_traceback)
            return
        logger.critical(
            "Необработанное исключение приложения",
            exc_info=(exc_type, exc_value, exc_traceback),
        )

    sys.excepthook = log_uncaught_exception
    logger.info("Запуск Solar Wind; журнал: %s", log_path)

    application = QApplication(sys.argv)
    application.setApplicationName("Solar Wind")
    application.setOrganizationName("Solar Wind")
    application.setApplicationVersion("0.4.0")

    database = Database(data_dir / "solar_wind.sqlite3")
    database.initialize()

    window = MainWindow(database)
    window.show()
    return application.exec()


if __name__ == "__main__":
    raise SystemExit(main())
