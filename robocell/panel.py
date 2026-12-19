"""Single operator display shared by the desktop app and the video recorder."""

from math import degrees

import cv2
from PyQt5.QtCore import QPointF, QRectF, Qt
from PyQt5.QtGui import QColor, QFont, QImage, QLinearGradient, QPainter, QPen, QPolygonF

from .cell import FAULTS, PHASES
from .scene import CORAL, CYAN, MINT, Scene

WIDTH, HEIGHT = 1440, 900
BACKGROUND = "#0a1018"
PANEL = "#111c29"
EDGE = "#263647"
MUTED = "#96aabe"
TEXT = "#ecf3fa"
AMBER = "#ff9948"
INK = "#14202e"
SEQUENCE = (("Index", "FEED"), ("Inspect", "SCAN"), ("Pick", "APPROACH"),
            ("Transfer", "LIFT"), ("Place", "PLACE"), ("Verify", "VERIFY"))


def clock(seconds):
    return f"{int(seconds / 3600):02d}:{int(seconds / 60) % 60:02d}:{seconds % 60:05.2f}"


class Panel:
    def __init__(self, cell):
        self.cell = cell
        self.speed = 1
        self.top = False
        self.buttons = {}
        self.fonts = {}

    def rect(self, left, top, width, height, fill, radius=8, border=None):
        self.pen.setPen(QPen(QColor(border), 1) if border else Qt.NoPen)
        self.pen.setBrush(QColor(fill) if isinstance(fill, str) else fill)
        self.pen.drawRoundedRect(QRectF(left, top, width, height), radius, radius)

    def line(self, left, top, right, bottom, color=EDGE, width=1):
        self.pen.setPen(QPen(QColor(color), width))
        self.pen.drawLine(QPointF(left, top), QPointF(right, bottom))

    def text(self, left, middle, message, size=16, color=TEXT, bold=False, mono=False, align="left"):
        key = (size, bold, mono)
        if key not in self.fonts:
            font = QFont("DejaVu Sans Mono" if mono else "DejaVu Sans")
            font.setPixelSize(size)
            font.setBold(bold)
            self.fonts[key] = font
        self.pen.setFont(self.fonts[key])
        self.pen.setPen(QColor(color))
        metrics = self.pen.fontMetrics()
        length = metrics.horizontalAdvance(message)
        offset = {"left": 0, "center": -length / 2, "right": -length}[align]
        self.pen.drawText(QPointF(left + offset, middle + (metrics.ascent() - metrics.descent()) / 2), message)

    def button(self, action, bounds, label, selected=False, enabled=True, primary=False):
        left, top, width, height = bounds
        if enabled:
            self.buttons[action] = QRectF(*bounds)
        fill = AMBER if primary and enabled else "#293d50" if selected else "#162433"
        foreground = INK if primary and enabled else TEXT if enabled else "#697c8e"
        self.rect(*bounds, fill, 7, None if primary and enabled else "#42596d" if selected else EDGE)
        self.text(left + width / 2, top + height / 2, label, 14, foreground, True, align="center")

    def header(self):
        for index in range(3):
            left = 28 + index * 12
            self.pen.setPen(Qt.NoPen)
            self.pen.setBrush(QColor(AMBER))
            self.pen.drawPolygon(QPolygonF([QPointF(left, 51), QPointF(left + 10, 51),
                                            QPointF(left + 20, 21), QPointF(left + 10, 21)]))
        self.text(86, 36, "RoboCell-X", 26, TEXT, True)
        self.line(269, 20, 269, 51)
        self.text(294, 37, "Flange inspection & sorting", 18, MUTED)
        self.text(915, 37, "SIMULATION   /   CELL 01", 14, MUTED, True, True)
        self.text(1151, 37, clock(self.cell.time), 15, TEXT, False, True)
        color = CORAL if self.cell.alarm else MINT if self.cell.running else AMBER
        self.rect(1289, 18, 123, 36, "#1a2934", 18)
        self.rect(1306, 32, 8, 8, color, 4)
        self.text(1325, 36, self.cell.status, 13, color, True)

    def workcell(self):
        gradient = QLinearGradient(28, 88, 28, 550)
        gradient.setColorAt(0, QColor("#172839"))
        gradient.setColorAt(1, QColor("#101c29"))
        self.rect(28, 88, 966, 538, gradient, 14, EDGE)
        self.pen.save()
        self.pen.setClipRect(QRectF(30, 95, 962, 452))
        for column in range(44, 994, 24):
            for row in range(110, 540, 24):
                self.rect(column, row, 1.6, 1.6, "#334558", 0)
        scene = Scene(self.pen, self.cell, self.top)
        scene.draw()
        self.pen.restore()
        self.text(52, 121, "Workcell", 20, TEXT, True)
        self.text(52, 151, "SCARA   /   4 AXES", 13, MUTED, True, True)
        self.button("iso", (759, 105, 109, 33), "Isometric", not self.top)
        self.button("top", (874, 105, 99, 33), "Top view", self.top)
        for name, location, color in (("PASS", (0.59, 0.18), MINT), ("REJECT", (0.59, -0.25), CORAL)):
            anchor = scene.point(*location, 0)
            label_left = 879
            self.line(anchor.x(), anchor.y(), label_left, anchor.y(), color)
            self.rect(label_left, anchor.y() - 14, 89, 28, INK, 5, color)
            self.text(label_left + 44, anchor.y(), name, 13, color, True, True, "center")
        if self.top:
            self.text(54, 445, f"FC-{self.cell.serial:04d}", 16, TEXT, True, True)
            self.text(54, 474, self.cell.phase, 16, TEXT, True, True)
        else:
            self.text(54, 500, f"FC-{self.cell.serial:04d}    /    {self.cell.phase}", 16, TEXT, True, True)
        vacuum = self.cell.plant.holding
        self.text(54, 503 if self.top else 525, "VACUUM   " + ("SEALED" if vacuum else "OPEN"), 13,
                  MINT if vacuum else MUTED, True, True)
        self.line(29, 547, 993, 547)
        active = max(index for index, item in enumerate(SEQUENCE)
                     if PHASES.index(item[1]) <= PHASES.index(self.cell.phase))
        for index, (label, _) in enumerate(SEQUENCE):
            middle = 108 + index * 161
            color = (CORAL if self.cell.alarm else AMBER) if index == active else MINT if index < active else MUTED
            if index < 5:
                self.line(middle + 12, 570, middle + 149, 570, MINT if index < active else "#35465b", 2)
            self.rect(middle - 6, 564, 12, 12, color if index <= active else EDGE, 6)
            if index == active:
                self.rect(middle - 10, 560, 20, 20, Qt.NoBrush, 10, color)
            self.text(middle, 598, label, 15, color, True, align="center")

    def camera(self):
        cell = self.cell
        self.rect(1012, 88, 400, 260, PANEL, 14, EDGE)
        self.text(1034, 121, "Vision inspection", 19, TEXT, True)
        self.text(1390, 121, "CAM 01", 14, MUTED, True, True, "right")
        self.rect(1034, 150, 174, 174, "#071321", 8, EDGE)
        reading = cell.measurement
        if reading:
            image = cv2.resize(reading.overlay, (168, 168), interpolation=cv2.INTER_AREA)
            picture = QImage(image.data, 168, 168, 504, QImage.Format_RGB888)
            self.pen.drawImage(QPointF(1037, 153), picture)
        else:
            self.text(1121, 236, "NO SIGNAL" if cell.alarm == "camera" else "AWAITING PART",
                      14, MUTED, True, True, "center")
        color = (MINT if reading.verdict == "PASS" else CORAL) if reading else MUTED
        self.text(1230, 166, reading.verdict if reading else "PENDING", 21, color, True)
        self.text(1230, 195, reading.reason if reading else "Acquiring image", 15, TEXT)
        self.line(1230, 218, 1390, 218)
        self.text(1230, 240, "Bores", 14, MUTED)
        self.text(1390, 240, f"{reading.count} / 6" if reading else "—", 15, TEXT, True, True, "right")
        self.text(1230, 270, "Radial Δ", 14, MUTED)
        self.text(1390, 270, f"{reading.deviation_mm:.2f} mm" if reading else "—", 15, TEXT, True, True, "right")
        self.text(1230, 306, "LIMIT  ±2.50 mm", 13, MUTED, False, True)

    def log(self):
        self.rect(1012, 364, 400, 262, PANEL, 14, EDGE)
        self.text(1034, 398, "Event log", 19, TEXT, True)
        self.button("export", (1279, 381, 111, 34), "Export CSV", enabled=bool(self.cell.records))
        colors = {"info": CYAN, "warning": AMBER, "alarm": CORAL, "ok": MINT}
        for index, (seconds, message, level) in enumerate(list(self.cell.events)[:6]):
            middle = 444 + index * 31
            self.rect(1034, middle - 3, 6, 6, colors[level], 3)
            self.text(1051, middle, clock(seconds)[3:], 12, MUTED, False, True)
            self.text(1127, middle, message, 13, TEXT)

    def metrics(self):
        cell = self.cell
        rows = cell.records
        completed = len(rows)
        cycle = f"{rows[-1].time_s / completed:.2f} s" if completed else "—"
        error = f"{rows[-1].placement_error_mm:.2f} mm" if completed else "—"
        self.rect(28, 642, 966, 136, PANEL, 14, EDGE)
        items = [("Completed", str(completed), TEXT), ("Passed", str(cell.passed), MINT),
                 ("Rejected", str(completed - cell.passed), CORAL), ("Avg. cycle", cycle, TEXT),
                 ("Last drop error", error, TEXT)]
        for index, (label, value, color) in enumerate(items):
            left = 55 + 188 * index
            if index:
                self.line(left - 27, 673, left - 27, 747)
            self.text(left, 685, label, 15, MUTED)
            self.text(left, 729, value, 28, color, True)
        self.rect(1012, 642, 400, 136, PANEL, 14, EDGE)
        if cell.alarm:
            self.text(1034, 674, FAULTS[cell.alarm], 18, CORAL, True)
            recoverable = cell.alarm in {"camera", "guard", "vacuum"}
            self.text(1034, 704, "Motion held. Reset, then resume." if recoverable else "Restart the simulation to clear.",
                      15, MUTED)
            self.button("reset", (1034, 724, 356, 37), "Reset interlock", enabled=recoverable, primary=True)
        else:
            self.text(1034, 674, "Fault injection", 18, TEXT, True)
            self.text(1034, 704, "Next scan or seal   /   Guard trips immediately", 13, MUTED)
            for index, action in enumerate(("camera", "vacuum", "guard")):
                armed = action in cell.pending
                self.button(action, (1034 + index * 121, 724, 114, 37),
                            action.title() + (" •" if armed else ""), primary=armed)

    def controls(self):
        self.line(28, 799, 1412, 799)
        running = self.cell.running
        self.button("toggle", (28, 824, 158, 50), "Ⅱ   Pause" if running else "▶   Resume",
                    enabled=not self.cell.alarm, primary=True)
        self.button("step", (196, 824, 117, 50), "Step 0.1 s", enabled=self.cell.status == "PAUSED")
        for index, speed in enumerate((1, 2, 4)):
            self.button(str(speed), (348 + index * 61, 824, 55, 50), f"{speed}×", self.speed == speed)
        self.line(561, 828, 561, 870)
        values = self.cell.plant.data.qpos
        for index, label in enumerate(("J1", "J2", "Z", "J4")):
            left = 602 + index * 173
            value = values[index]
            formatted = f"{value * 1000:.1f} mm" if index == 2 else f"{degrees(value):.1f}°"
            self.text(left, 849, label, 14, MUTED, True, True)
            self.text(left + 34, 849, formatted, 17, TEXT, True, True)
        self.text(1412, 849, "MuJoCo  /  500 Hz", 14, MUTED, True, True, "right")

    def render(self, device, footer=0):
        self.pen = QPainter(device)
        try:
            self.pen.setRenderHint(QPainter.Antialiasing)
            self.pen.fillRect(0, 0, device.width(), device.height(), QColor(BACKGROUND))
            viewport = device.height() - footer
            self.scale = min(device.width() / WIDTH, viewport / HEIGHT)
            self.origin = QPointF((device.width() - WIDTH * self.scale) / 2,
                                  (viewport - HEIGHT * self.scale) / 2)
            self.pen.translate(self.origin)
            self.pen.scale(self.scale, self.scale)
            self.buttons.clear()
            self.header()
            self.workcell()
            self.camera()
            self.log()
            self.metrics()
            self.controls()
        finally:
            self.pen.end()

    def hit(self, point):
        location = (point - self.origin) / self.scale
        return next((key for key, bounds in self.buttons.items() if bounds.contains(location)), None)
