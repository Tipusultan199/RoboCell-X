"""Deterministic 100 Hz virtual PLC. No device interfaces or wall-clock inputs."""

from collections import deque
from dataclasses import dataclass
from math import pi

import numpy as np

from . import vision
from .motion import CAMERA, CONTACT, HEIGHT, HOME, INFEED, STATIONS, Plant, blend

PHASES = ("FEED", "SCAN", "APPROACH", "LOWER", "GRIP", "LIFT", "TRANSFER",
          "PLACE", "RELEASE", "VERIFY", "RETRACT")
MOTION = {"APPROACH", "LOWER", "LIFT", "TRANSFER", "PLACE", "RETRACT"}
KINDS = ("good", "missing", "offset")
FAULTS = {
    "camera": "No valid camera target",
    "vacuum": "Vacuum seal timeout",
    "guard": "Access guard opened",
    "motion": "Axis settling timeout",
    "transfer": "Payload tracking lost",
    "placement": "Drop outside tolerance",
    "target": "Invalid motion target",
}
DROP_TOLERANCE_MM = 4.0


@dataclass(frozen=True)
class Cycle:
    serial: int
    stock: str
    route: str
    reason: str
    bores: int
    radial_error_mm: float
    fixed_error_mm: float
    detection_error_mm: float
    placement_error_mm: float
    cycle_s: float
    time_s: float
    correct: bool


class Cell:
    def __init__(self, seed=7):
        self.seed = seed
        self.rng = np.random.default_rng(seed)
        self.plant = Plant()
        self.events = deque(maxlen=80)
        self.records = []
        self.pending = set()
        self.alarm = None
        self.running = True
        self.serial = 0
        self.passed = 0
        self.recoveries = 0
        self._load()

    @property
    def time(self):
        return round(self.plant.data.time, 6)

    @property
    def elapsed(self):
        return self.time - self.entered

    @property
    def status(self):
        if self.alarm:
            return "FAULT"
        return "RUNNING" if self.running else "PAUSED"

    def log(self, message, level="info"):
        self.events.appendleft((self.time, message, level))

    def _load(self):
        self.serial += 1
        self.started = self.time
        self.stock = str(self.rng.choice(KINDS, p=[0.70, 0.15, 0.15]))
        self.angle = self.rng.uniform(0, pi / 3)
        self.plant.load(self.rng.uniform(-0.014, 0.014, 2))
        self.measurement = None
        self.frame = None
        self._enter("FEED")
        self.log(f"FC-{self.serial:04d}  /  Indexing stock")

    def _enter(self, phase):
        self.phase = phase
        self.entered = self.time
        try:
            if phase == "FEED":
                self.plant.plan(HOME, HEIGHT)
            elif phase in MOTION:
                point = self.measurement.center if phase in ("APPROACH", "LOWER", "LIFT") else self.bin
                height = {"LOWER": CONTACT, "PLACE": CONTACT + 0.003}.get(phase, HEIGHT)
                self.plant.plan(point, height)
        except ValueError:
            self._trip("target")

    def _trip(self, fault):
        self.alarm = fault
        self.running = False
        self.log(FAULTS[fault], "alarm")

    def command(self, action):
        if action == "guard" and not self.alarm:
            self._trip("guard")
        elif action in ("camera", "vacuum") and not self.alarm:
            if action in self.pending:
                self.pending.remove(action)
                self.log(f"Cancelled {action} fault")
            else:
                self.pending.add(action)
                self.log(f"Armed {action} fault", "warning")
        elif action == "reset" and self.alarm in {"camera", "vacuum", "guard"}:
            if self.alarm != "guard":
                self.entered = self.time
            self.alarm = None
            self.recoveries += 1
            self.log("Interlock reset. Awaiting start", "ok")
        elif action in ("start", "pause") and not self.alarm:
            self.running = action == "start"
            self.log("Cycle started" if self.running else "Motion paused")
        else:
            return False
        return True

    def _scan(self):
        if "camera" in self.pending:
            self.pending.remove("camera")
            self.frame = np.zeros((vision.SIZE, vision.SIZE), dtype=np.uint8)
        else:
            self.frame = vision.capture(self.plant.part, self.stock, self.angle, self.rng)
        self.measurement = vision.inspect(self.frame)
        if self.measurement is None:
            self._trip("camera")
            return
        self.fixed_error = float(np.linalg.norm(CAMERA - self.plant.part[:2]) * 1000)
        self.detection_error = float(np.linalg.norm(self.measurement.center - self.plant.part[:2]) * 1000)
        self.bin = STATIONS[self.measurement.verdict]
        self.log(f"{self.measurement.verdict}  /  {self.measurement.reason}",
                 "ok" if self.measurement.verdict == "PASS" else "warning")
        self._enter("APPROACH")

    def _verify(self):
        position = self.plant.part
        self.drop_error = float(np.linalg.norm(position[:2] - self.bin) * 1000)
        settled = np.linalg.norm(self.plant.data.qvel[5:8]) < 0.01
        if self.drop_error > DROP_TOLERANCE_MM or abs(position[2] - 0.015) > 0.001 or not settled:
            self._trip("placement")
            return
        self.log(f"Placement verified  /  {self.drop_error:.2f} mm", "ok")
        self._enter("RETRACT")

    def _finish(self):
        reading = self.measurement
        accepted = reading.verdict == "PASS"
        self.passed += int(accepted)
        self.records.append(Cycle(
            self.serial, self.stock, reading.verdict, reading.reason, reading.count,
            round(reading.deviation_mm, 4), round(self.fixed_error, 4), round(self.detection_error, 4),
            round(self.drop_error, 4), round(self.time - self.started, 4),
            self.time, accepted == (self.stock == "good"),
        ))
        self._load()

    def tick(self):
        if not self.running:
            return
        phase = self.phase
        elapsed = self.elapsed
        plant = self.plant
        if phase == "FEED":
            plant.data.ctrl[4] = (CAMERA[0] - INFEED[0]) * blend(elapsed / 1.2)
        if phase == "FEED" or phase in MOTION:
            done = plant.move(elapsed)
            if not done and elapsed > plant.duration + 0.55:
                self._trip("motion")
                return
        plant.advance()
        if phase in {"LIFT", "TRANSFER", "PLACE"}:
            relative = plant.tcp - plant.part
            if not plant.holding or np.linalg.norm(relative - [0, 0, 0.015]) > 0.008:
                self._trip("transfer")
                return
        if phase == "FEED":
            if done and elapsed >= 1.42:
                self._enter("SCAN")
        elif phase == "SCAN":
            if elapsed >= 0.32:
                self._scan()
        elif phase == "GRIP":
            if elapsed >= 0.1 and "vacuum" not in self.pending and plant.grip():
                self.log("Vacuum seal confirmed")
                self._enter("LIFT")
            elif elapsed >= 0.45:
                self.pending.discard("vacuum")
                self._trip("vacuum")
        elif phase == "RELEASE":
            plant.release()
            self._enter("VERIFY")
        elif phase == "VERIFY":
            if elapsed >= 0.22:
                self._verify()
        elif done:
            if phase == "RETRACT":
                self._finish()
            else:
                self._enter(PHASES[PHASES.index(phase) + 1])
