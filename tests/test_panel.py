import os
import unittest

import numpy as np
from PyQt5.QtCore import Qt
from PyQt5.QtTest import QTest

from robocell.desktop import Cell, Window, application


class OperatorTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        os.environ["QT_QPA_PLATFORM"] = "offscreen"
        cls.app = application()

    def test_dashboard_controls(self):
        window = Window(Cell(1))
        window.timer.stop()
        window.show()
        self.addCleanup(window.close)

        def click(name):
            window.grab()
            panel = window.panel
            location = panel.origin + panel.buttons[name].center() * panel.scale
            QTest.mouseClick(window, Qt.LeftButton, pos=location.toPoint())

        click("toggle")
        click("step")
        self.assertAlmostEqual(window.cell.time, 0.1)
        click("top")
        self.assertTrue(window.panel.top)
        click("4")
        self.assertEqual(window.panel.speed, 4)
        click("camera")
        click("toggle")
        for _ in range(200):
            window.cell.tick()
        self.assertEqual(window.cell.status, "FAULT")
        click("reset")
        self.assertEqual(window.cell.status, "PAUSED")
        click("toggle")
        for _ in range(50):
            window.cell.tick()
        self.assertIsNotNone(window.cell.measurement)
        self.assertTrue(np.any(window.cell.frame))
        click("guard")
        self.assertEqual(window.cell.alarm, "guard")
