"""Общий стиль интерфейса. Цвета берутся из палитры, поэтому светлая и тёмная темы работают."""

from __future__ import annotations

APP_STYLE = """
QLabel#pageTitle { font-size: 21px; font-weight: 650; padding: 8px 0; }
QLabel#sectionTitle { font-size: 15px; font-weight: 600; padding: 10px 0 2px 0; }
QLabel#flareLabel { font-size: 14px; font-weight: 600; padding: 6px 0; }
QLabel#muted { font-size: 11px; }
QGroupBox {
    border: 1px solid palette(mid); border-radius: 8px;
    margin-top: 14px; padding: 12px 10px 8px 10px;
}
QGroupBox::title {
    subcontrol-origin: margin; subcontrol-position: top left;
    left: 12px; padding: 0 6px; font-weight: 600;
}
QHeaderView::section { padding: 5px 8px; font-weight: 600; }
QLineEdit { padding: 5px 8px; border-radius: 6px; }
QPushButton { padding: 8px 14px; }
QTabBar::tab { padding: 7px 14px; }
QTableView { alternate-background-color: palette(alternate-base); }
"""
