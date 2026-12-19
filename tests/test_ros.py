import importlib.util
import unittest

from robocell.cell import Cell


@unittest.skipUnless(importlib.util.find_spec("rclpy"), "ROS 2 is not sourced")
class RosTests(unittest.TestCase):
    def test_telemetry_serialization(self):
        from builtin_interfaces.msg import Time
        from rclpy.serialization import deserialize_message, serialize_message

        from robocell.ros import camera_image, telemetry

        cell = Cell(1)
        for _ in range(250):
            cell.tick()
        stamp = Time(sec=42, nanosec=7)
        joints, pose, status = telemetry(cell, stamp)
        image = camera_image(cell.frame, stamp)
        for message in (joints, pose, status, image):
            decoded = deserialize_message(serialize_message(message), type(message))
            self.assertEqual(decoded.header.stamp, stamp)
        self.assertEqual(image.data.tobytes(), cell.frame.tobytes())
        self.assertEqual(len(joints.position), 4)
        self.assertAlmostEqual(pose.pose.position.z, joints.position[2])
        cell.command("guard")
        diagnostic = telemetry(cell, stamp)[2].status[0]
        self.assertEqual(diagnostic.level, diagnostic.ERROR)
