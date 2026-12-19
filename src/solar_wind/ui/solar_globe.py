"""Интерактивная процедурная 3D-модель Солнца."""

from __future__ import annotations

import math
import time

from OpenGL.GL import *
from PySide6.QtCore import QTimer, Qt
from PySide6.QtOpenGLWidgets import QOpenGLWidget


class SolarGlobe(QOpenGLWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.yaw = -20.0
        self.pitch = 15.0
        self.zoom = 3.4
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
        glEnable(GL_BLEND)
        glBlendFunc(GL_SRC_ALPHA, GL_ONE_MINUS_SRC_ALPHA)
        glEnable(GL_COLOR_MATERIAL)
        glColorMaterial(GL_FRONT_AND_BACK, GL_AMBIENT_AND_DIFFUSE)
        glEnable(GL_LIGHTING)
        glEnable(GL_LIGHT0)
        glLightfv(GL_LIGHT0, GL_POSITION, (2.0, 3.0, 4.0, 1.0))
        glLightfv(GL_LIGHT0, GL_DIFFUSE, (1.0, 0.75, 0.42, 1.0))
        glLightfv(GL_LIGHT0, GL_AMBIENT, (0.25, 0.12, 0.06, 1.0))
        glEnable(GL_NORMALIZE)
        glShadeModel(GL_SMOOTH)

    def resizeGL(self, width, height):
        glViewport(0, 0, width, height)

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
        glTranslatef(0, 0, -self.zoom)
        glRotatef(self.pitch, 1, 0, 0)
        glRotatef(self.yaw, 0, 1, 0)

        elapsed = time.monotonic() - self.started
        self._draw_corona(elapsed)
        self._draw_surface(elapsed)
        self._draw_regions()

    def _draw_surface(self, elapsed):
        slices = 64
        stacks = 40

        glEnable(GL_LIGHTING)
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

                    wave = (
                        math.sin(lon * 37 + elapsed * 0.7)
                        * math.sin(lat * 43 - elapsed * 0.5)
                        + 0.45 * math.sin(lon * 91 + lat * 67)
                    )

                    spot = 0.0
                    for sx, sy, size in (
                        (-0.8, 0.25, 0.11),
                        (0.25, -0.3, 0.075),
                        (0.65, 0.48, 0.06),
                    ):
                        distance = (x - sx) ** 2 + (y - sy) ** 2
                        spot = max(spot, math.exp(-distance / size) * 0.85)

                    glow = max(0.0, min(1.0, 0.65 + wave * 0.13))
                    glColor3f(
                        glow * (1.0 - spot * 0.8),
                        glow * 0.40 * (1.0 - spot * 0.9),
                        glow * 0.055 * (1.0 - spot),
                    )
                    glNormal3f(x, y, z)
                    glVertex3f(x, y, z)

        glEnd()

    def _draw_corona(self, elapsed):
        glDisable(GL_LIGHTING)
        glLineWidth(2.0)

        for index in range(9):
            phase = elapsed * 0.35 + index * 0.7
            radius = 1.08 + 0.035 * math.sin(phase)

            glColor4f(1.0, 0.38 + index * 0.025, 0.08, 0.48)
            glBegin(GL_LINE_STRIP)

            for step in range(101):
                t = step / 100 * math.pi
                x = radius * math.cos(t)
                z = radius * math.sin(t) * 0.75
                y = 0.22 * math.sin(t) + 0.12 * math.sin(phase)
                glVertex3f(x, y, z)

            glEnd()

        glLineWidth(1.0)
        for radius in (1.06, 1.10, 1.15):
            glColor4f(1.0, 0.32, 0.06, 0.22)
            glBegin(GL_LINE_LOOP)

            for i in range(128):
                angle = 2 * math.pi * i / 128
                glVertex3f(
                    radius * math.cos(angle),
                    radius * math.sin(angle),
                    0,
                )

            glEnd()

        glEnable(GL_LIGHTING)

    def _draw_regions(self):
        glDisable(GL_LIGHTING)
        glPointSize(11)
        glColor3f(0.25, 0.95, 1.0)
        glBegin(GL_POINTS)

        for region in self.regions:
            lat = region.get("latitude")
            lon = region.get("longitude")

            if lat is None or lon is None:
                continue

            lat = math.radians(float(lat))
            lon = math.radians(float(lon))

            x = 1.012 * math.cos(lat) * math.sin(lon)
            y = 1.012 * math.sin(lat)
            z = 1.012 * math.cos(lat) * math.cos(lon)
            glVertex3f(x, y, z)

        glEnd()
        glEnable(GL_LIGHTING)

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self.last_mouse = event.position().toPoint()

    def mouseMoveEvent(self, event):
        if self.last_mouse is None:
            return

        current = event.position().toPoint()
        delta = current - self.last_mouse
        self.yaw += delta.x() * 0.55
        self.pitch = max(-85, min(85, self.pitch + delta.y() * 0.55))
        self.last_mouse = current
        self.update()

    def mouseReleaseEvent(self, event):
        self.last_mouse = None

    def wheelEvent(self, event):
        self.zoom -= event.angleDelta().y() / 120 * 0.22
        self.zoom = max(2.0, min(7.0, self.zoom))
        self.update()
