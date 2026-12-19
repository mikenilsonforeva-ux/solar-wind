"""Интерактивная художественная 3D-модель Солнца с маркерами NOAA."""

from __future__ import annotations

import math
import time

from OpenGL.GL import *
from PySide6.QtCore import QTimer, Qt
from PySide6.QtOpenGLWidgets import QOpenGLWidget

from solar_wind.data.providers.solar_regions import parse_noaa_location


def fit_solar_globe_zoom(width: int, height: int, *, vertical_fov_degrees: float = 48.0, visible_radius: float = 1.36, margin: float = 1.12) -> float:
    """Return camera distance that fits the full Sun and corona in the viewport."""
    aspect = max(1, width) / max(1, height)
    half_fov = math.radians(vertical_fov_degrees / 2.0)
    limiting_aspect = min(1.0, aspect)
    return visible_radius * margin / (math.tan(half_fov) * limiting_aspect)


class SolarGlobe(QOpenGLWidget):
    """Процедурная модель; корона и текстура декоративные, маркеры — NOAA."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.yaw = -20.0
        self.pitch = 15.0
        self.zoom = fit_solar_globe_zoom(420, 420)
        self.last_mouse = None
        self.regions = []
        self.started = time.monotonic()

        self.timer = QTimer(self)
        self.timer.timeout.connect(self.update)
        self.timer.start(33)

        self.setMinimumSize(420, 420)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)

    def set_regions(self, regions):
        self.regions = regions or []
        self.update()

    def initializeGL(self):
        glClearColor(0.008, 0.012, 0.027, 1.0)
        glEnable(GL_DEPTH_TEST)
        glDepthFunc(GL_LEQUAL)
        glEnable(GL_BLEND)
        glBlendFunc(GL_SRC_ALPHA, GL_ONE_MINUS_SRC_ALPHA)
        glEnable(GL_COLOR_MATERIAL)
        glColorMaterial(GL_FRONT_AND_BACK, GL_AMBIENT_AND_DIFFUSE)
        glEnable(GL_LIGHTING)
        glEnable(GL_LIGHT0)
        glLightfv(GL_LIGHT0, GL_POSITION, (2.0, 3.0, 4.0, 1.0))
        glLightfv(GL_LIGHT0, GL_DIFFUSE, (1.0, 0.78, 0.48, 1.0))
        glLightfv(GL_LIGHT0, GL_AMBIENT, (0.30, 0.15, 0.07, 1.0))
        glEnable(GL_NORMALIZE)
        glShadeModel(GL_SMOOTH)

    def resizeGL(self, width, height):
        glViewport(0, 0, width, height)
        # Refit the complete disk and outer coronal arcs after viewport changes.
        self.zoom = fit_solar_globe_zoom(width, height)

    def paintGL(self):
        glClear(GL_COLOR_BUFFER_BIT | GL_DEPTH_BUFFER_BIT)

        aspect = max(1, self.width()) / max(1, self.height())
        near = 0.1
        top = near * math.tan(math.radians(24))

        glMatrixMode(GL_PROJECTION)
        glLoadIdentity()
        glFrustum(-top * aspect, top * aspect, -top, top, near, 100)

        glMatrixMode(GL_MODELVIEW)
        glLoadIdentity()
        glTranslatef(0.0, 0.0, -self.zoom)

        elapsed = time.monotonic() - self.started
        glRotatef(self.pitch, 1.0, 0.0, 0.0)
        glRotatef(self.yaw + elapsed * 1.15, 0.0, 1.0, 0.0)

        # Сначала непрозрачная фотосфера записывает глубину.
        self._draw_surface(elapsed)

        # Прозрачная корона рисуется поверх фотосферы, но тест глубины
        # оставляет только дуги, находящиеся перед видимой поверхностью.
        self._draw_corona(elapsed)
        self._draw_regions()

    def _draw_surface(self, elapsed):
        slices = 96
        stacks = 64

        glEnable(GL_LIGHTING)
        glDepthMask(GL_TRUE)
        glBegin(GL_TRIANGLES)

        for j in range(stacks):
            lat0 = -math.pi / 2 + math.pi * j / stacks
            lat1 = -math.pi / 2 + math.pi * (j + 1) / stacks

            for i in range(slices):
                lon0 = 2 * math.pi * i / slices
                lon1 = 2 * math.pi * (i + 1) / slices
                vertices = (
                    (lat0, lon0), (lat0, lon1), (lat1, lon1),
                    (lat0, lon0), (lat1, lon1), (lat1, lon0),
                )

                for lat, lon in vertices:
                    x = math.cos(lat) * math.sin(lon)
                    y = math.sin(lat)
                    z = math.cos(lat) * math.cos(lon)

                    # Декоративная грануляция, не являющаяся научным снимком.
                    grain = (
                        math.sin(lon * 43 + elapsed * 0.42)
                        * math.sin(lat * 51 - elapsed * 0.31)
                        + 0.35 * math.sin(lon * 97 + lat * 83)
                        + 0.18 * math.sin(lon * 173 - lat * 121)
                    )
                    brightness = max(0.42, min(1.0, 0.78 + grain * 0.075))
                    glColor3f(
                        brightness,
                        brightness * (0.36 + 0.035 * grain),
                        brightness * (0.035 + 0.012 * max(0.0, grain)),
                    )
                    glNormal3f(x, y, z)
                    glVertex3f(x, y, z)

        glEnd()

    def _draw_corona(self, elapsed):
        glPushAttrib(
            GL_ENABLE_BIT | GL_CURRENT_BIT | GL_LINE_BIT | GL_DEPTH_BUFFER_BIT
        )
        glDisable(GL_LIGHTING)
        glEnable(GL_DEPTH_TEST)
        glDepthMask(GL_FALSE)
        glLineWidth(1.8)

        # Большие корональные петли. Их форма — художественная анимация.
        for index in range(11):
            phase = elapsed * 0.32 + index * 0.57
            radius = 1.075 + 0.035 * math.sin(phase)
            tilt = (index - 5) * 0.105
            alpha = 0.20 + 0.12 * (0.5 + 0.5 * math.sin(phase))

            glColor4f(1.0, 0.36 + index * 0.018, 0.075, alpha)
            glBegin(GL_LINE_STRIP)
            for step in range(121):
                angle = math.pi * step / 120
                x = radius * math.cos(angle)
                z = radius * math.sin(angle) * 0.82
                y = tilt * math.sin(angle) + 0.045 * math.sin(phase + angle * 2)
                glVertex3f(x, y, z)
            glEnd()

        # Слабое внешнее свечение в нескольких плоскостях.
        glLineWidth(1.0)
        for index, radius in enumerate((1.10, 1.145, 1.19)):
            glColor4f(1.0, 0.29, 0.055, 0.13 - index * 0.025)
            glBegin(GL_LINE_LOOP)
            for step in range(160):
                angle = 2 * math.pi * step / 160
                glVertex3f(
                    radius * math.cos(angle),
                    radius * math.sin(angle) * 0.72,
                    0.0,
                )
            glEnd()

        # Несколько подвижных дуг плазмы над лимбом.
        for index in range(4):
            phase = elapsed * 0.55 + index * math.pi / 2
            center = index * math.pi / 2 + 0.25
            glColor4f(1.0, 0.48, 0.12, 0.38)
            glBegin(GL_LINE_STRIP)
            for step in range(41):
                t = step / 40
                angle = center + (t - 0.5) * 0.72
                height = 0.10 + 0.24 * math.sin(math.pi * t)
                height *= 0.82 + 0.18 * math.sin(phase)
                r = 1.005 + height
                glVertex3f(
                    r * math.cos(angle),
                    height * 0.48,
                    r * math.sin(angle),
                )
            glEnd()

        glDepthMask(GL_TRUE)
        glPopAttrib()

    def _draw_regions(self):
        glPushAttrib(
            GL_ENABLE_BIT | GL_CURRENT_BIT | GL_POINT_BIT | GL_DEPTH_BUFFER_BIT
        )
        glDisable(GL_LIGHTING)
        glEnable(GL_DEPTH_TEST)
        glDepthMask(GL_FALSE)

        visible = []
        for region in self.regions:
            position = parse_noaa_location(region.get("location"))
            if position is None:
                continue
            latitude, cmd = position
            # За краем видимого диска координаты не проецируем на лицевую сторону.
            if abs(cmd) > 88.0:
                continue

            lat = math.radians(latitude)
            lon = math.radians(cmd)
            radius = 1.009
            x = radius * math.cos(lat) * math.sin(lon)
            y = radius * math.sin(lat)
            z = radius * math.cos(lat) * math.cos(lon)
            area = region.get("area")
            try:
                point_size = max(7.0, min(17.0, 6.0 + math.sqrt(max(0.0, float(area or 0)) * 0.5)))
            except (TypeError, ValueError):
                point_size = 8.0
            visible.append((x, y, z, point_size))

        # Размер тёмного ядра зависит от площади области в каталоге NOAA.
        glColor4f(0.10, 0.025, 0.008, 0.95)
        for x, y, z, point_size in visible:
            glPointSize(point_size)
            glBegin(GL_POINTS)
            glVertex3f(x, y, z)
            glEnd()

        # Бирюзовая точка — условная подсветка координаты каталога.
        glPointSize(4.0)
        glColor4f(0.25, 0.95, 1.0, 0.95)
        glBegin(GL_POINTS)
        for x, y, z, point_size in visible:
            glVertex3f(x, y, z * 1.001)
        glEnd()

        glDepthMask(GL_TRUE)
        glPopAttrib()

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self.last_mouse = event.position().toPoint()

    def mouseMoveEvent(self, event):
        if self.last_mouse is None:
            return

        current = event.position().toPoint()
        delta = current - self.last_mouse
        self.yaw += delta.x() * 0.55
        self.pitch = max(-85.0, min(85.0, self.pitch + delta.y() * 0.55))
        self.last_mouse = current
        self.update()

    def mouseReleaseEvent(self, event):
        self.last_mouse = None

    def wheelEvent(self, event):
        self.zoom -= event.angleDelta().y() / 120 * 0.22
        self.zoom = max(2.0, min(7.0, self.zoom))
        self.update()
