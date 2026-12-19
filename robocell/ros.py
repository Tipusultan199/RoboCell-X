"""Opt-in ROS 2 transport. All callbacks run on the GUI thread."""

from array import array
from time import monotonic

import rclpy
from diagnostic_msgs.msg import DiagnosticArray, DiagnosticStatus, KeyValue
from geometry_msgs.msg import PoseStamped
from sensor_msgs.msg import Image, JointState
from std_msgs.msg import Header
from std_srvs.srv import Trigger

from .motion import JOINTS


def telemetry(cell, stamp):
    data = cell.plant.data
    header = Header(stamp=stamp, frame_id="cell_world")
    joints = JointState(header=header, name=list(JOINTS), position=data.qpos[:4].tolist(),
                        velocity=data.qvel[:4].tolist())
    pose = PoseStamped(header=header)
    pose.pose.position.x, pose.pose.position.y, pose.pose.position.z = cell.plant.tcp.tolist()
    orientation = pose.pose.orientation
    orientation.w, orientation.x, orientation.y, orientation.z = data.body("tool").xquat.tolist()
    status = DiagnosticStatus(name="robocell_x/controller", hardware_id="simulation",
                              message=cell.alarm or cell.status,
                              level=DiagnosticStatus.ERROR if cell.alarm else DiagnosticStatus.OK)
    values = {"phase": cell.phase, "serial": cell.serial, "sim_seconds": cell.time,
              "holding": cell.plant.holding, "completed": len(cell.records),
              "route": cell.measurement.verdict if cell.measurement else "PENDING"}
    status.values = [KeyValue(key=key, value=str(value)) for key, value in values.items()]
    return joints, pose, DiagnosticArray(header=header, status=[status])


def camera_image(frame, stamp):
    height, width = frame.shape
    return Image(header=Header(stamp=stamp, frame_id="inspection_camera"),
                 encoding="mono8", height=height, width=width, step=width,
                 data=array("B", frame.tobytes()))


class Bridge:
    def __init__(self, cell):
        rclpy.init(args=[])
        self.cell = cell
        self.node = rclpy.create_node("cell", namespace="/robocell_x")
        self.publishers = (
            self.node.create_publisher(JointState, "joint_states", 10),
            self.node.create_publisher(PoseStamped, "tool_pose", 10),
            self.node.create_publisher(DiagnosticArray, "status", 10),
        )
        self.camera = self.node.create_publisher(Image, "camera/image_raw", 2)
        for command in ("start", "pause", "guard", "camera", "vacuum", "reset"):
            self.node.create_service(Trigger, "command/" + command, self.handler(command))
        self.last_frame = None
        self.next_publish = 0.0

    def handler(self, command):
        def callback(request, response):
            response.success = self.cell.command(command)
            response.message = self.cell.alarm or self.cell.status
            return response
        return callback

    def poll(self):
        rclpy.spin_once(self.node, timeout_sec=0.0)
        now = monotonic()
        if now < self.next_publish:
            return
        self.next_publish = now + 0.05
        stamp = self.node.get_clock().now().to_msg()
        for publisher, message in zip(self.publishers, telemetry(self.cell, stamp)):
            publisher.publish(message)
        frame = self.cell.frame
        if frame is not None and frame is not self.last_frame:
            self.camera.publish(camera_image(frame, stamp))
        self.last_frame = frame

    def close(self):
        self.node.destroy_node()
        rclpy.try_shutdown()
