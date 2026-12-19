"""Run with the C++ observer on an isolated ROS domain with local DDS enabled."""

import time
import unittest

import rclpy
from diagnostic_msgs.msg import DiagnosticArray, DiagnosticStatus
from std_srvs.srv import Trigger

from robocell.cell import Cell
from robocell.ros import Bridge


class LiveMiddleware(unittest.TestCase):
    def test_observer_and_pause_service(self):
        cell = Cell(1)
        bridge = Bridge(cell)
        self.addCleanup(bridge.close)
        probe = rclpy.create_node("robocell_probe")
        self.addCleanup(probe.destroy_node)
        levels = []

        def receive(message):
            levels.append(message.status[0].level)

        probe.create_subscription(DiagnosticArray, "/robocell_x/kinematics", receive, 10)
        client = probe.create_client(Trigger, "/robocell_x/command/pause")
        result = None
        deadline = time.monotonic() + 20
        while time.monotonic() < deadline:
            cell.tick()
            bridge.poll()
            rclpy.spin_once(probe, timeout_sec=0.005)
            if levels.count(DiagnosticStatus.OK) >= 5 and client.service_is_ready() and result is None:
                result = client.call_async(Trigger.Request())
            if result is not None and result.done():
                break
        self.assertNotIn(DiagnosticStatus.ERROR, levels)
        self.assertGreaterEqual(levels.count(DiagnosticStatus.OK), 5)
        self.assertIsNotNone(result)
        self.assertTrue(result.done())
        self.assertTrue(result.result().success)
        self.assertEqual(cell.status, "PAUSED")


if __name__ == "__main__":
    unittest.main()
