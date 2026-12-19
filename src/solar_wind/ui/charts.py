"""Лёгкий график на QPainter: линия или столбцы, без внешних зависимостей."""

from __future__ import annotations

from datetime import datetime, timezone

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QPainter, QPen, QPolygonF
from PySide6.QtWidgets import QWidget

from solar_wind.data.persistence import parse_utc


class SeriesChart(QWidget):
    """Один ряд (время, значение). Пропуски (None) разрывают линию, а не рисуются нулём."""

    def __init__(self, title: str, unit: str = "", *, bars: bool = False,
                 color: str = "#e8a33d", y_min: float | None = None,
                 y_max: float | None = None, thresholds: tuple[float, ...] = (),
                 log_scale: bool = False) -> None:
        super().__init__()
        self.title, self.unit, self.bars = title, unit, bars
        self.color = QColor(color)
        self.fixed_min, self.fixed_max = y_min, y_max
        self.thresholds = thresholds
        self.log_scale = log_scale
        self._points: list[tuple[datetime, float | None]] = []
        self.setMinimumHeight(150)

    def set_points(self, points: list[tuple[str, float | None]]) -> None:
        parsed = [(parse_utc(t), v) for t, v in points]
        self._points = sorted(
            ((t, v) for t, v in parsed if t is not None), key=lambda item: item[0]
        )
        self.update()

    @property
    def point_count(self) -> int:
        return len(self._points)

    def _y_range(self) -> tuple[float, float]:
        values = [v for _, v in self._points if v is not None]
        if self.log_scale:
            values = [v for v in values if v > 0]
        low = self.fixed_min if self.fixed_min is not None else (min(values) if values else 0.0)
        high = self.fixed_max if self.fixed_max is not None else (max(values) if values else 1.0)
        if self.log_scale and self.fixed_min is None and values:
            low = min(values)
        if high <= low:
            high = low + 1.0
        if self.fixed_min is None and self.fixed_max is None and not self.log_scale:
            pad = (high - low) * 0.08
            low, high = low - pad, high + pad
        return low, high

    def paintEvent(self, _event) -> None:  # noqa: N802 - Qt API
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        text = self.palette().color(self.foregroundRole())
        muted = QColor(text)
        muted.setAlpha(110)
        painter.setPen(text)
        painter.drawText(8, 16, f"{self.title}, {self.unit}" if self.unit else self.title)

        plot = QRectF(46, 26, max(self.width() - 56, 10), max(self.height() - 46, 10))
        painter.setPen(QPen(muted, 1))
        painter.drawRect(plot)
        if not self._points or all(v is None for _, v in self._points):
            painter.drawText(plot, Qt.AlignmentFlag.AlignCenter, "Нет данных")
            return

        low, high = self._y_range()
        t0, t1 = self._points[0][0], self._points[-1][0]
        span = max((t1 - t0).total_seconds(), 1.0)

        def to_y(value: float) -> float:
            if self.log_scale:
                import math
                value = max(value, low)
                frac = (math.log10(value) - math.log10(low)) / (math.log10(high) - math.log10(low))
            else:
                frac = (value - low) / (high - low)
            return plot.bottom() - min(max(frac, 0.0), 1.0) * plot.height()

        # Для столбцов оставляем поля по краям, чтобы крайние не выходили за рамку.
        margin = plot.width() / (len(self._points) * 2 + 1) if self.bars else 0.0
        inner_left, inner_width = plot.left() + margin, plot.width() - 2 * margin

        def to_x(stamp: datetime) -> float:
            return inner_left + (stamp - t0).total_seconds() / span * inner_width

        for level in self.thresholds:
            if low <= level <= high:
                painter.setPen(QPen(muted, 1, Qt.PenStyle.DashLine))
                painter.drawLine(QPointF(plot.left(), to_y(level)), QPointF(plot.right(), to_y(level)))
        painter.setPen(text)
        painter.drawText(2, int(plot.top()) + 4, f"{high:.3g}")
        painter.drawText(2, int(plot.bottom()), f"{low:.3g}")
        local = "%d.%m %H:%M"
        painter.drawText(int(plot.left()), self.height() - 6,
                         t0.astimezone().strftime(local))
        painter.drawText(int(plot.right()) - 90, self.height() - 6,
                         t1.astimezone().strftime(local))

        if self.bars:
            width = max(plot.width() / (len(self._points) + 1) * 0.8, 1.0)
            baseline = to_y(max(low, 0.0))
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(self.color)
            for stamp, value in self._points:
                if value is not None:
                    top = to_y(value)
                    painter.drawRect(QRectF(to_x(stamp) - width / 2, min(top, baseline),
                                            width, abs(baseline - top)))
            return

        painter.setPen(QPen(self.color, 1.6))
        run: list[QPointF] = []
        for stamp, value in self._points + [(datetime.now(timezone.utc), None)]:
            if value is None or (self.log_scale and value <= 0):
                if len(run) > 1:
                    painter.drawPolyline(QPolygonF(run))
                run = []
            else:
                run.append(QPointF(to_x(stamp), to_y(value)))
