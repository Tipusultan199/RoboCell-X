"""Joint-space control and a switchable vacuum constraint for a 2R-P-R SCARA."""

from math import acos, atan2, cos, sin, sqrt
from pathlib import Path

import mujoco
import numpy as np

JOINTS = ("shoulder", "elbow", "slide", "wrist")
BASE = (0.0, 0.16)
LINKS = (0.40, 0.36)
HOME = (-0.18, -0.23)
INFEED = (-0.84, -0.25)
CAMERA = (-0.32, -0.25)
STATIONS = {"PASS": (0.44, 0.18), "REJECT": (0.44, -0.25)}
HEIGHT = 0.20
CONTACT = 0.030
SEAL_RADIUS_MM = 5.0
MAX_SPEED = np.array([3.4, 3.6, 0.70, 4.0])
MAX_ACCEL = np.array([12.0, 13.0, 3.6, 15.0])


def solve(point, height, yaw=0.0):
    horizontal, vertical = np.subtract(point, BASE)
    first, second = LINKS
    cosine = (horizontal**2 + vertical**2 - first**2 - second**2) / (2 * first * second)
    if abs(cosine) >= 1:
        raise ValueError("Unreachable or singular target")
    elbow = acos(cosine)
    shoulder = atan2(vertical, horizontal) - atan2(second * sin(elbow), first + second * cosine)
    return np.array([shoulder, elbow, height, yaw - shoulder - elbow])


def blend(fraction):
    phase = min(1.0, max(0.0, fraction))
    return phase**3 * (10 + phase * (-15 + 6 * phase))


def travel_time(start, target):
    distance = np.abs(target - start)
    velocity_time = max(1.875 * distance / MAX_SPEED)
    acceleration_time = sqrt(max(10 / sqrt(3) * distance / MAX_ACCEL))
    return max(0.18, velocity_time, acceleration_time)


class Plant:
    def __init__(self):
        self.model = mujoco.MjModel.from_xml_path(str(Path(__file__).with_name("scene.xml")))
        self.data = mujoco.MjData(self.model)
        self.period = self.model.opt.timestep * 5
        self.data.qpos[:4] = self.data.ctrl[:4] = solve(HOME, HEIGHT)
        mujoco.mj_forward(self.model, self.data)

    @property
    def tcp(self):
        return self.data.site("tcp").xpos

    @property
    def part(self):
        return self.data.body("flange").xpos

    @property
    def holding(self):
        return bool(self.data.eq_active[0])

    def load(self, offset):
        self.data.qpos[4] = self.data.ctrl[4] = 0.0
        self.data.qvel[4:] = 0.0
        self.data.qpos[5:7] = np.add(INFEED, offset)
        self.data.qpos[7:] = [0.0151, 1, 0, 0, 0]
        mujoco.mj_forward(self.model, self.data)

    def plan(self, point, height):
        target = solve(point, height)
        lower, upper = self.model.jnt_range[:4].T
        if (target < lower).any() or (target > upper).any():
            raise ValueError("Target exceeds joint limits")
        self.start = self.data.ctrl[:4].copy()
        self.target = target
        self.duration = travel_time(self.start, self.target)

    def move(self, elapsed):
        self.data.ctrl[:4] = self.start + (self.target - self.start) * blend(elapsed / self.duration)
        error = np.abs(self.data.qpos[:4] - self.target)
        return elapsed >= self.duration and (error < [0.002, 0.002, 0.0007, 0.003]).all()

    def grip(self):
        relative = self.part - self.tcp
        if np.linalg.norm(relative[:2]) * 1000 > SEAL_RADIUS_MM or abs(relative[2] + 0.015) > 0.002:
            return False
        tool = self.data.body("tool")
        self.model.eq_data[0, 3:6] = tool.xmat.reshape(3, 3).T @ relative
        inverse = np.empty(4)
        mujoco.mju_negQuat(inverse, tool.xquat)
        mujoco.mju_mulQuat(self.model.eq_data[0, 6:10], inverse, self.data.body("flange").xquat)
        self.data.eq_active[0] = True
        return True

    def release(self):
        self.data.eq_active[0] = False

    def advance(self):
        mujoco.mj_step(self.model, self.data, nstep=5)
        mujoco.mj_forward(self.model, self.data)
