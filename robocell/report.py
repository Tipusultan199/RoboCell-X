"""Reproducible shift metrics and a per-workpiece audit trail."""

import csv
import json
from dataclasses import asdict, fields
from pathlib import Path

import numpy as np

from .cell import Cell, Cycle
from .motion import SEAL_RADIUS_MM


def summary(cell):
    rows = cell.records
    if not rows:
        return {"seed": cell.seed, "completed": 0}
    durations = [row.cycle_s for row in rows]
    errors = [row.placement_error_mm for row in rows]
    fixed = np.array([row.fixed_error_mm for row in rows])
    vision = np.array([row.detection_error_mm for row in rows])
    return {
        "seed": cell.seed,
        "completed": len(rows),
        "passed": cell.passed,
        "rejected": len(rows) - cell.passed,
        "false_accepts": sum(not row.correct and row.route == "PASS" for row in rows),
        "false_rejects": sum(not row.correct and row.route == "REJECT" for row in rows),
        "simulated_seconds": rows[-1].time_s,
        "mean_cycle_s": round(float(np.mean(durations)), 3),
        "parts_per_sim_hour": round(3600 * len(rows) / rows[-1].time_s, 1),
        "fixed_median_mm": round(float(np.median(fixed)), 4),
        "vision_median_mm": round(float(np.median(vision)), 4),
        "seal_radius_mm": SEAL_RADIUS_MM,
        "fixed_within_radius": int(np.count_nonzero(fixed <= SEAL_RADIUS_MM)),
        "vision_within_radius": int(np.count_nonzero(vision <= SEAL_RADIUS_MM)),
        "p95_placement_mm": round(float(np.percentile(errors, 95)), 4),
        "max_placement_mm": max(errors),
        "max_detection_mm": max(row.detection_error_mm for row in rows),
        "recoveries": cell.recoveries,
    }


def export(cell, directory):
    folder = Path(directory)
    folder.mkdir(exist_ok=True, parents=True)
    with (folder / "cycles.csv").open("w", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=[field.name for field in fields(Cycle)])
        writer.writeheader()
        writer.writerows(asdict(row) for row in cell.records)
    metrics = summary(cell)
    (folder / "summary.json").write_text(json.dumps(metrics, indent=2) + "\n")
    return metrics


def run_batch(cycles, seed):
    cell = Cell(seed)
    while len(cell.records) < cycles:
        cell.tick()
        if cell.alarm or cell.time - cell.started > 15:
            raise RuntimeError(f"Part {cell.serial}, {cell.phase}: {cell.alarm or 'cycle timeout'}")
    return cell
