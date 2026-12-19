"""Qt desktop entry point. The controller itself always advances by 10 ms."""

import os
from datetime import datetime
from pathlib import Path
from time import monotonic

from PyQt5.QtCore import QLocale, Qt, QTimer
from PyQt5.QtWidgets import QApplication, QWidget

from .cell import Cell
from .panel import Panel
from .report import export


def application():
    for key in ("QT_QPA_PLATFORM_PLUGIN_PATH", "QT_QPA_FONTDIR"):
        if "cv2/qt/" in os.environ.get(key, ""):
            os.environ.pop(key)
    QLocale.setDefault(QLocale.c())
    return QApplication.instance() or QApplication(["RoboCell-X"])


class Window(QWidget):
    def __init__(self, cell, bridge=None):
        super().__init__()
        self.setWindowTitle("RoboCell-X   /   Simulated flange inspection")
        self.setMinimumSize(900, 563)
        available = self.screen().availableGeometry()
        width = min(1440, int(available.width() * 0.92), int(available.height() * 1.4))
        self.resize(width, int(width * 0.625))
        self.setMouseTracking(True)
        self.cell = cell
        self.bridge = bridge
        self.panel = Panel(cell)
        self.last = monotonic()
        self.credit = 0.0
        self.timer = QTimer(self)
        self.timer.setTimerType(Qt.PreciseTimer)
        self.timer.timeout.connect(self.advance)
        self.timer.start(16)

    def advance(self):
        now = monotonic()
        elapsed = min(0.1, now - self.last)
        self.last = now
        if self.bridge:
            self.bridge.poll()
            self.update()
        if self.cell.running:
            self.credit += elapsed * self.panel.speed
            while self.credit >= self.cell.plant.period:
                self.cell.tick()
                self.credit -= self.cell.plant.period
            self.update()

    def paintEvent(self, event):
        self.panel.render(self)

    def mouseMoveEvent(self, event):
        action = self.panel.hit(event.localPos())
        self.setCursor(Qt.PointingHandCursor if action else Qt.ArrowCursor)

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            self.dispatch(self.panel.hit(event.localPos()))

    def keyPressEvent(self, event):
        if event.isAutoRepeat():
            return
        actions = {Qt.Key_Space: "toggle", Qt.Key_Period: "step", Qt.Key_R: "reset",
                   Qt.Key_G: "guard", Qt.Key_C: "camera", Qt.Key_V: "vacuum",
                   Qt.Key_T: "iso" if self.panel.top else "top"}
        self.dispatch(actions.get(event.key()))

    def dispatch(self, action):
        if action == "toggle":
            self.cell.command("pause" if self.cell.running else "start")
        elif action == "step" and self.cell.status == "PAUSED":
            self.cell.running = True
            for _ in range(10):
                self.cell.tick()
            self.cell.running = False
        elif action in ("iso", "top"):
            self.panel.top = action == "top"
        elif action in ("1", "2", "4"):
            self.panel.speed = int(action)
        elif action == "export":
            directory = Path("runs") / datetime.now().strftime("%Y%m%d-%H%M%S-%f")
            try:
                export(self.cell, directory)
                self.cell.log("CSV + JSON saved in runs/", "ok")
            except OSError:
                self.cell.log("Export failed. Check permissions", "alarm")
        elif action:
            self.cell.command(action)
        self.update()


def run(seed, ros=False):
    app = application()
    cell = Cell(seed)
    bridge = None
    if ros:
        from .ros import Bridge
        bridge = Bridge(cell)
    try:
        window = Window(cell, bridge)
        window.show()
        return app.exec_()
    finally:
        if bridge:
            bridge.close()
