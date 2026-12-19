"""Orthographic workcell view driven by measured MuJoCo body transforms."""

from math import atan2, cos, pi, sin

from PyQt5.QtCore import QPointF, QRectF, Qt
from PyQt5.QtGui import QColor, QLinearGradient, QPainterPath, QPen, QPolygonF

from .motion import BASE, CAMERA, STATIONS
from .vision import bores

SILVER = ("#fbfdff", "#aabccd", "#687f98", "#c9d6e0")
GRAPHITE = ("#415063", "#28384b", "#142033", "#344458")
CHROME = ("#c4d6e3", "#647d96", "#324961", "#dceaff")
ORANGE = ("#ff9a3c", "#f4771f", "#bf440d", "#ff9830")
CYAN = "#62d9ff"
MINT = "#50e0af"
CORAL = "#ff7968"


class Scene:
    def __init__(self, painter, cell, top):
        self.pen = painter
        self.cell = cell
        self.plant = cell.plant
        self.top = top
        self.scale = 326 if top else 369
        self.cosine = 1 if top else 0.93
        self.sine = 0 if top else 0.368
        self.tilt = 1 if top else 0.384
        self.depth = 0 if top else 0.855

    def point(self, horizontal, vertical, height):
        across = self.cosine * horizontal + self.sine * vertical
        back = self.cosine * vertical - self.sine * horizontal
        return QPointF(
            550 + across * self.scale,
            (351 if self.top else 362) - (self.tilt * back + height * self.depth) * self.scale,
        )

    def fill(self, color, stroke=None):
        self.pen.setBrush(QColor(color) if isinstance(color, str) else color)
        self.pen.setPen(QPen(QColor(stroke), 0.85) if stroke else Qt.NoPen)

    def line(self, start, end, color, width=1):
        self.pen.setPen(QPen(QColor(color), width, Qt.SolidLine, Qt.RoundCap))
        self.pen.drawLine(self.point(*start), self.point(*end))

    def box(self, center, size, bottom, top, palette=GRAPHITE):
        horizontal, vertical = center
        half_width, half_depth = size[0] / 2, size[1] / 2

        def corners(height):
            return [self.point(horizontal + side * half_width, vertical + edge * half_depth, height)
                    for side, edge in [(-1, -1), (1, -1), (1, 1), (-1, 1)]]

        low, high = corners(bottom), corners(top)
        for index in range(2):
            self.fill(palette[index + 1])
            self.pen.drawPolygon(QPolygonF([low[index], low[index + 1], high[index + 1], high[index]]))
        self.fill(palette[0], palette[3])
        self.pen.drawPolygon(QPolygonF(high))

    def drum(self, center, radius, bottom, top, palette=GRAPHITE):
        above = self.point(*center, top)
        below = self.point(*center, bottom)
        width = self.scale * radius
        height = width * self.tilt
        if not self.top and top > bottom:
            gradient = QLinearGradient(above.x() - width, 0, above.x() + width, 0)
            for stop, tone in [(0, 2), (0.26, 1), (0.43, 3), (0.74, 1), (1, 2)]:
                gradient.setColorAt(stop, QColor(palette[tone]))
            self.fill(gradient)
            self.pen.drawEllipse(below, width, height)
            self.pen.drawRect(QRectF(above.x() - width, above.y(), width * 2, below.y() - above.y()))
        self.fill(palette[0], palette[3] if radius > 0.02 else None)
        self.pen.drawEllipse(above, width, height)

    def link(self, start, end, radius, bottom, top, palette):
        angle = atan2(end[1] - start[1], end[0] - start[0])
        normal = (-sin(angle) * radius, cos(angle) * radius)
        edges = [(point[0] + side * normal[0], point[1] + side * normal[1])
                 for point, side in [(start, 1), (end, 1), (end, -1), (start, -1)]]
        for index in (0, 2):
            left, right = edges[index:index + 2]
            self.fill(palette[1])
            self.pen.drawPolygon(QPolygonF([self.point(*left, bottom), self.point(*right, bottom),
                                            self.point(*right, top), self.point(*left, top)]))
        self.drum(start, radius, bottom, top, palette)
        self.drum(end, radius, bottom, top, palette)
        self.fill(palette[0])
        self.pen.drawPolygon(QPolygonF([self.point(*edge, top) for edge in edges]))

    def bolts(self, center, radius, count, height):
        for index in range(count):
            angle = 2 * pi * index / count
            horizontal = center[0] + cos(angle) * radius
            vertical = center[1] + sin(angle) * radius
            self.drum((horizontal, vertical), 0.007, height, height + 0.003, GRAPHITE)

    def deck(self):
        self.box((-0.075, 0), (1.87, 1.06), -0.18, -0.153, GRAPHITE)
        self.box((-0.075, 0), (1.87, 1.06), -0.153, -0.095,
                 ("#45566b", "#324157", "#243245", "#6b829a"))
        for index in range(-9, 9):
            horizontal = index / 10
            self.line((horizontal, -0.52, -0.094), (horizontal, 0.52, -0.094), "#516278", 0.8)
            for offset in range(-5, 6):
                self.fill("#2f4057")
                self.pen.drawEllipse(self.point(horizontal, offset / 10, -0.094), 1.55, 1.1)
        for side in (-0.48, 0.48):
            self.line((-0.96, side, -0.094), (0.81, side, -0.094), "#728197")
            for end in (-0.974, 0.824):
                self.drum((end, side), 0.014, -0.095, -0.09, GRAPHITE)
        for index in range(7):
            horizontal = -0.96 + index * 0.04
            self.line((horizontal, -0.531, -0.14), (horizontal + 0.024, -0.531, -0.108), "#ffad44", 5)
        self.line((-0.64, -0.531, -0.12), (0.8, -0.531, -0.12), "#141f31", 2)
        self.box((-0.76, 0.21), (0.29, 0.31), -0.095, 0.075)
        self.box((-0.76, 0.21), (0.27, 0.29), 0.075, 0.088, CHROME)
        for index in range(8):
            horizontal = -0.85 + index * 0.015
            self.line((horizontal, 0.13, 0.089), (horizontal, 0.26, 0.089), "#4a6071", 2)
        mast = (-0.69, 0.29)
        self.drum(mast, 0.044, 0.085, 0.112)
        self.drum(mast, 0.013, 0.112, 0.27, CHROME)
        for index, (active, color) in enumerate([(self.cell.running, MINT),
                                                 (self.cell.status == "PAUSED", "#ffab33"),
                                                 (self.cell.alarm, CORAL)]):
            height = 0.27 + index * 0.039
            self.drum(mast, 0.03, height, height + 0.037,
                      (color, color, "#465869", "#ffffff") if active else GRAPHITE)
        self.drum(mast, 0.031, 0.387, 0.397, GRAPHITE)

    def conveyor(self):
        self.box((-0.587, -0.25), (0.80, 0.31), -0.095, -0.022)
        self.box((-0.587, -0.25), (0.79, 0.255), -0.022, -0.01,
                 ("#1d2b3a", "#101724", "#131e2c", "#83929e"))
        offset = self.plant.data.qpos[4] % 0.04
        for index in range(19):
            horizontal = -0.98 + index * 0.04 + offset
            self.line((horizontal, -0.37, -0.009), (horizontal, -0.13, -0.009), "#36475a", 2)
        for side in (-0.391, -0.109):
            self.box((-0.587, side), (0.805, 0.024), -0.045, 0, CHROME)
            for index in range(6):
                self.drum((-0.95 + index * 0.145, side), 0.007, 0, 0.003)
        self.box((self.plant.data.body("shuttle").xpos[0], -0.25), (0.23, 0.24), -0.01, 0,
                 ("#304859", "#121f29", "#152433", "#687e91"))
        for horizontal in (-0.76, -0.69, -0.62):
            for side in (-1, 1):
                self.line((horizontal, -0.25 + 0.045 * side, 0), (horizontal + 0.035, -0.25, 0),
                          "#8597a6", 2.6)
        for side in (-1, 1):
            for edge in (-1, 1):
                corner = (CAMERA[0] + side * 0.107, CAMERA[1] + edge * 0.107, 0.005)
                self.line(corner, (corner[0] - side * 0.04, corner[1], 0.005), CYAN, 2)
                self.line(corner, (corner[0], corner[1] - edge * 0.04, 0.005), CYAN, 2)

    def tray(self, center, color):
        self.box(center, (0.326, 0.326), -0.095, -0.052)
        self.box(center, (0.326, 0.326), -0.052, -0.038, (color,) * 4)
        self.box(center, (0.326, 0.326), -0.038, 0, CHROME)
        self.box(center, (0.289, 0.289), 0, 0, ("#213343",) * 3 + (color,))
        self.drum(center, 0.10, 0, 0, ("#183040",) * 3 + (color,))
        for offset in (-1, 1):
            for edge in (-1, 1):
                self.drum((center[0] + offset * 0.124, center[1] + edge * 0.124), 0.011, 0, 0.009, CHROME)
        self.line((center[0] - 0.04, center[1], 0), (center[0] + 0.04, center[1], 0), color, 1.5)
        self.line((center[0], center[1] - 0.04, 0), (center[0], center[1] + 0.04, 0), color, 1.5)

    def flange(self):
        horizontal, vertical, height = self.plant.part
        center = (horizontal, vertical)
        top = height + 0.015
        self.drum(center, 0.065, height - 0.015, top, SILVER)
        self.drum(center, 0.061, top, top, CHROME)
        self.drum(center, 0.025, top, top + 0.003, SILVER)
        for across, back in bores(self.cell.stock, self.cell.angle):
            self.drum((horizontal + across, vertical + back), 0.007, top, top, GRAPHITE)
        if self.cell.phase == "SCAN":
            scan = CAMERA[0] - 0.1 + (self.cell.elapsed % 0.33) * 0.61
            self.line((scan, -0.355, 0.04), (scan, -0.145, 0.04), CYAN, 3)

    def robot(self):
        elbow = self.plant.data.body("forearm").xpos[:2]
        wrist = self.plant.tcp[:2]
        tip = self.plant.tcp[2]
        self.drum(BASE, 0.169, -0.095, -0.075)
        self.drum(BASE, 0.166, -0.075, -0.05, CHROME)
        self.bolts(BASE, 0.14, 10, -0.05)
        self.drum(BASE, 0.122, -0.05, -0.022)
        self.drum(BASE, 0.111, -0.022, 0.032, SILVER)
        self.drum(BASE, 0.112, 0.032, 0.047, CHROME)
        self.drum(BASE, 0.111, 0.047, 0.21, SILVER)
        self.drum(BASE, 0.112, 0.21, 0.236, ORANGE)
        self.drum(BASE, 0.105, 0.236, 0.27)
        self.flange()
        self.spindle(wrist, tip)
        self.link(BASE, elbow, 0.085, 0.27, 0.361, SILVER)
        self.drum(BASE, 0.074, 0.361, 0.375, CHROME)
        self.drum(BASE, 0.051, 0.375, 0.387)
        self.bolts(BASE, 0.063, 8, 0.375)
        self.drum(elbow, 0.079, 0.35, 0.384)
        self.link(elbow, wrist, 0.074, 0.384, 0.466, ORANGE)
        self.drum(elbow, 0.062, 0.466, 0.482)
        self.drum(elbow, 0.048, 0.482, 0.49, CHROME)
        self.bolts(elbow, 0.035, 6, 0.49)
        start = self.point(*BASE, 0.39)
        end = self.point(*elbow, 0.49)
        harness = QPainterPath(start)
        harness.cubicTo(start + QPointF(0, -105 * self.depth), end + QPointF(-50, -78 * self.depth), end)
        self.pen.setBrush(Qt.NoBrush)
        for color, width in [("#111c29", 12), ("#415168", 8), ("#657789", 2)]:
            self.pen.setPen(QPen(QColor(color), width, Qt.SolidLine, Qt.RoundCap))
            self.pen.drawPath(harness)
        self.drum(wrist, 0.066, 0.457, 0.49, SILVER)
        self.drum(wrist, 0.045, 0.49, 0.508, GRAPHITE)
        self.drum(wrist, 0.021, 0.508, tip + 0.49, CHROME)
        self.drum(wrist, 0.026, tip + 0.49, tip + 0.505, GRAPHITE)

    def spindle(self, wrist, tip):
        self.drum(wrist, 0.022, tip + 0.047, 0.385, CHROME)
        self.drum(wrist, 0.043, 0.335, 0.385, GRAPHITE)
        self.drum(wrist, 0.032, tip + 0.02, tip + 0.083, GRAPHITE)
        self.drum(wrist, 0.033, tip + 0.041, tip + 0.056,
                  (MINT,) * 4 if self.plant.holding else ORANGE)
        self.drum(wrist, 0.023, tip, tip + 0.02, GRAPHITE)

    def draw(self):
        self.deck()
        if not self.top:
            elbow = self.plant.data.body("forearm").xpos[:2]
            for start, end in [(BASE, elbow), (elbow, self.plant.tcp[:2])]:
                self.line((*start, -0.094), (*end, -0.094), "#38101a26", 46)
        self.tray(STATIONS["PASS"], MINT)
        self.tray(STATIONS["REJECT"], CORAL)
        self.conveyor()
        self.robot()
