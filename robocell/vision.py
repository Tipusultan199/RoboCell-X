"""Calibrated orthographic camera and independent six-bore inspection."""

from dataclasses import dataclass
from math import cos, pi, sin

import cv2
import numpy as np

from .motion import CAMERA

SIZE = 256
SCALE = 1200.0
CENTER = SIZE // 2
RING = 0.044
TOLERANCE_MM = 2.5


@dataclass(frozen=True)
class Measurement:
    center: tuple
    verdict: str
    reason: str
    count: int
    deviation_mm: float
    overlay: np.ndarray


def bores(kind, angle):
    for index in range(6):
        if index == 1 and kind == "missing":
            continue
        radius = RING + (0.009 if index == 3 and kind == "offset" else 0.0)
        phase = angle + index * pi / 3
        yield radius * cos(phase), radius * sin(phase)


def capture(position, kind, angle, rng):
    image = np.full((SIZE, SIZE), 39, np.uint8)
    for row in range(0, SIZE, 12):
        cv2.line(image, (0, row), (SIZE, row), 47, 2)
    center = np.rint(CENTER + (position[:2] - CAMERA) * [SCALE, -SCALE]).astype(int)
    cv2.circle(image, center, 78, 221, -1, cv2.LINE_AA)
    cv2.circle(image, center, 73, 189, -1, cv2.LINE_AA)
    cv2.circle(image, center, 31, 206, -1, cv2.LINE_AA)
    for offset in bores(kind, angle):
        pixel = np.rint(center + np.multiply(offset, [SCALE, -SCALE])).astype(int)
        cv2.circle(image, pixel, 9, 237, -1, cv2.LINE_AA)
        cv2.circle(image, pixel, 7, 30, -1, cv2.LINE_AA)
    noisy = image.astype(float) + rng.normal(0, 4, image.shape) + np.linspace(-12, 12, SIZE)
    return cv2.GaussianBlur(np.clip(noisy, 0, 255).astype(np.uint8), (3, 3), 0.7)


def inspect(image):
    _, mask = cv2.threshold(image, 110, 255, cv2.THRESH_BINARY)
    contours, tree = cv2.findContours(mask, cv2.RETR_CCOMP, cv2.CHAIN_APPROX_SIMPLE)
    candidates = [index for index, contour in enumerate(contours) if cv2.contourArea(contour) > 10000]
    if len(candidates) != 1:
        return None
    outer = candidates[0]
    (column, row), radius = cv2.minEnclosingCircle(contours[outer])
    if not 76 < radius < 81 or min(column, row, SIZE - column, SIZE - row) < radius + 2:
        return None
    point = (CAMERA[0] + (column - CENTER) / SCALE, CAMERA[1] - (row - CENTER) / SCALE)
    display = cv2.cvtColor(image, cv2.COLOR_GRAY2RGB)
    center = (round(column), round(row))
    cv2.circle(display, center, round(radius + 4), (83, 213, 251), 2, cv2.LINE_AA)
    cv2.drawMarker(display, center, (30, 145, 192), cv2.MARKER_CROSS, 22, 2)
    deviations = []
    for index, contour in enumerate(contours):
        if tree[0, index, 3] != outer or not 90 < cv2.contourArea(contour) < 260:
            continue
        (bore_col, bore_row), _ = cv2.minEnclosingCircle(contour)
        distance = np.hypot(bore_col - column, bore_row - row) / SCALE
        error = float(abs(distance - RING) * 1000)
        deviations.append(error)
        color = (52, 236, 169) if error <= TOLERANCE_MM else (255, 93, 66)
        cv2.circle(display, (round(bore_col), round(bore_row)), 12, color, 2, cv2.LINE_AA)
    count = len(deviations)
    worst = max(deviations, default=0.0)
    if count != 6:
        reason = "Bore count"
    elif worst > TOLERANCE_MM:
        reason = "Radial offset"
    else:
        reason = "In tolerance"
    verdict = "PASS" if count == 6 and worst <= TOLERANCE_MM else "REJECT"
    return Measurement(point, verdict, reason, count, worst, display)
