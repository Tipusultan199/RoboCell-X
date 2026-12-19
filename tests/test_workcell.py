import csv
import json
import tempfile
import unittest
from pathlib import Path

import numpy as np

from robocell.cell import Cell, PHASES
from robocell.motion import CAMERA, HEIGHT, HOME, MAX_ACCEL, MAX_SPEED, STATIONS, Plant, blend, solve, travel_time
from robocell.report import export, run_batch, summary
from robocell.vision import SIZE, capture, inspect


def advance_until(cell, predicate):
    for _ in range(1500):
        if predicate():
            return
        cell.tick()
    raise AssertionError(f"Timeout in {cell.phase}, alarm={cell.alarm}")


class VisionTests(unittest.TestCase):
    def test_pose_and_defect_sweep(self):
        rng = np.random.default_rng(46)
        for stock, count, reason in [("good", 6, "In tolerance"), ("missing", 5, "Bore count"),
                                      ("offset", 6, "Radial offset")]:
            for angle in np.linspace(0, np.pi, 30):
                point = CAMERA + rng.uniform(-0.016, 0.016, 2)
                result = inspect(capture(point, stock, angle, rng))
                self.assertEqual(result.count, count)
                self.assertEqual(result.reason, reason)
                self.assertEqual(result.verdict == "PASS", stock == "good")
                self.assertLess(np.linalg.norm(result.center - point), 0.0007)

    def test_rejects_blank_saturated_and_clipped_frames(self):
        for intensity in (0, 255):
            self.assertIsNone(inspect(np.full((SIZE, SIZE), intensity, np.uint8)))
        image = capture(np.add(CAMERA, [0.07, 0]), "good", 0, np.random.default_rng(1))
        self.assertIsNone(inspect(image))


class MotionTests(unittest.TestCase):
    def test_ik_round_trip_against_mujoco(self):
        plant = Plant()
        for point in (HOME, CAMERA, *STATIONS.values()):
            plant.data.qpos[:4] = plant.data.ctrl[:4] = solve(point, HEIGHT)
            plant.advance()
            np.testing.assert_allclose(plant.tcp, [*point, HEIGHT], atol=1e-6)

    def test_forbidden_targets_and_unsealed_pick(self):
        plant = Plant()
        for point, height in [((3, 1), HEIGHT), ((0, 0.16), HEIGHT), (CAMERA, 0.4)]:
            with self.assertRaises(ValueError):
                plant.plan(point, height)
        self.assertFalse(plant.grip())
        self.assertFalse(plant.holding)

    def test_profile_speed_and_acceleration_limits(self):
        start, target = solve(CAMERA, HEIGHT), solve(STATIONS["PASS"], HEIGHT)
        duration = travel_time(start, target)
        profile = np.array([start + (target - start) * blend(phase) for phase in np.linspace(0, 1, 1001)])
        velocity = np.diff(profile, axis=0) * 1000 / duration
        acceleration = np.diff(velocity, axis=0) * 1000 / duration
        self.assertTrue((np.abs(velocity) <= MAX_SPEED).all())
        self.assertTrue((np.abs(acceleration) <= MAX_ACCEL).all())


class CellTests(unittest.TestCase):
    def test_full_sequence_and_payload_clearance(self):
        cell = Cell(1)
        phases = []
        while not cell.records and cell.time < 10 and not cell.alarm:
            if not phases or phases[-1] != cell.phase:
                phases.append(cell.phase)
            if cell.phase == "TRANSFER":
                self.assertTrue(cell.plant.holding)
                self.assertGreater(cell.plant.part[2], 0.17)
            cell.tick()
        self.assertEqual(phases, list(PHASES))
        self.assertEqual(len(cell.records), 1)
        self.assertFalse(cell.plant.holding)

    def test_latched_faults_retry_the_same_part(self):
        for action in ("camera", "vacuum", "guard"):
            with self.subTest(action=action):
                cell = Cell(1)
                if action == "guard":
                    advance_until(cell, lambda: cell.phase == "TRANSFER")
                self.assertTrue(cell.command(action))
                advance_until(cell, lambda: cell.alarm)
                self.assertEqual(cell.alarm, action)
                self.assertFalse(cell.command("start"))
                position = cell.plant.data.qpos.copy()
                stopped = cell.time
                for _ in range(50):
                    cell.tick()
                np.testing.assert_array_equal(position, cell.plant.data.qpos)
                self.assertTrue(cell.command("reset"))
                self.assertEqual(cell.status, "PAUSED")
                cell.tick()
                self.assertEqual(cell.time, stopped)
                self.assertTrue(cell.command("start"))
                advance_until(cell, lambda: len(cell.records) == 1)
                self.assertEqual(cell.recoveries, 1)
                self.assertEqual(cell.records[0].serial, 1)
                self.assertTrue(cell.records[0].correct)

    def test_lost_payload_stops_without_credit(self):
        cell = Cell(1)
        advance_until(cell, lambda: cell.phase == "TRANSFER")
        cell.plant.release()
        cell.tick()
        self.assertEqual(cell.alarm, "transfer")
        self.assertFalse(cell.command("reset"))
        self.assertFalse(cell.records)

    def test_misplaced_payload_never_counts(self):
        cell = Cell(1)
        advance_until(cell, lambda: cell.phase == "VERIFY")
        cell.plant.data.qpos[5] += 0.02
        advance_until(cell, lambda: cell.alarm)
        self.assertEqual(cell.alarm, "placement")
        self.assertFalse(cell.records)

    def test_stalled_axis_times_out(self):
        cell = Cell()
        advance_until(cell, lambda: cell.phase == "APPROACH")
        cell.plant.model.actuator_gainprm[0, 0] = 0
        cell.plant.model.actuator_biasprm[0, 1] = 0
        advance_until(cell, lambda: cell.alarm)
        self.assertEqual(cell.alarm, "motion")

    def test_reproducible_mixed_shift_and_exports(self):
        cell = run_batch(8, 1)
        self.assertEqual(cell.records, run_batch(8, 1).records)
        self.assertEqual({row.stock for row in cell.records}, {"good", "missing", "offset"})
        self.assertTrue(all(row.correct for row in cell.records))
        metrics = summary(cell)
        self.assertGreater(metrics["fixed_median_mm"], metrics["vision_median_mm"])
        self.assertEqual(metrics["vision_within_radius"], 8)
        self.assertLess(metrics["max_placement_mm"], 1.0)
        self.assertLess(metrics["mean_cycle_s"], 6.5)
        with tempfile.TemporaryDirectory() as folder:
            export(cell, folder)
            with (Path(folder) / "cycles.csv").open() as stream:
                self.assertEqual(len(list(csv.DictReader(stream))), 8)
            self.assertEqual(json.loads((Path(folder) / "summary.json").read_text()), metrics)
