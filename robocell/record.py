"""Render a deterministic, captioned demonstration without a display or GPU."""

import os
import subprocess
from pathlib import Path

from PyQt5.QtGui import QColor, QImage, QPainter

from .cell import Cell
from .desktop import application
from .panel import AMBER, HEIGHT, TEXT, WIDTH, Panel

FPS = 25
DURATION = 28
CAPTIONS = (
    (0, "01   INDEX", "The moving shuttle carries a flange into the inspection station."),
    (1.8, "02   INSPECT", "OpenCV finds six bores and converts the center from pixels to robot coordinates."),
    (3.4, "03   SORT", "A four-axis SCARA transfers the part. The controller verifies its landing after release."),
    (6.0, "04   CHALLENGE", "The next flange arrives with one bore missing. The controller only receives an image."),
    (7.8, "05   REJECT", "Five of six bores detected. The same robot routes the flange to the reject tray."),
    (11.8, "06   INJECT", "A simulated vacuum failure is armed for the next pickup."),
    (13.5, "07   MEASURE", "All six bores are present, but one falls outside the radial tolerance."),
    (15.2, "08   INTERLOCK", "No seal confirmed. Transfer is inhibited and the simulated clock stops."),
    (17.2, "09   RESET", "Reset clears the fault. A separate start command is required to retry."),
    (18.6, "10   RECOVER", "The seal is restored. The same part completes its original reject route."),
    (21.4, "11   REPEAT", "Automatic operation resumes. Each completed cycle is available for CSV export."),
    (24.6, "12   VERIFY", "After the drop, position and velocity must settle before the cycle can count."),
)


def draw_caption(image, panel, seconds):
    _, title, message = next(item for item in reversed(CAPTIONS) if item[0] <= seconds)
    panel.pen = QPainter(image)
    try:
        panel.pen.fillRect(0, HEIGHT, WIDTH, 86, QColor("#192738"))
        panel.pen.fillRect(0, HEIGHT, int(WIDTH * seconds / DURATION), 3, QColor(AMBER))
        panel.text(30, HEIGHT + 44, title, 19, AMBER, True, True)
        panel.text(260, HEIGHT + 44, message, 21, TEXT)
    finally:
        panel.pen.end()


def record(directory):
    os.environ["QT_QPA_PLATFORM"] = "offscreen"
    app = application()
    folder = Path(directory)
    folder.mkdir(exist_ok=True, parents=True)
    cell = Cell(1)
    panel = Panel(cell)
    image = QImage(WIDTH, HEIGHT + 86, QImage.Format_RGB888)
    commands = {295: "vacuum", 430: "reset", 465: "start"}
    args = ["ffmpeg", "-nostdin", "-v", "error", "-y", "-f", "rawvideo", "-pixel_format", "rgb24",
            "-video_size", f"{WIDTH}x{image.height()}", "-framerate", str(FPS), "-i", "pipe:0",
            "-c:v", "libx264", "-crf", "18", "-threads", "4", "-pix_fmt", "yuv420p",
            "-movflags", "+faststart", str(folder / "demo.mp4")]
    with subprocess.Popen(args, stdin=subprocess.PIPE) as encoder:
        for frame in range(DURATION * FPS):
            if frame in commands and not cell.command(commands[frame]):
                raise RuntimeError("Unexpected demonstration state")
            for _ in range(100 // FPS):
                cell.tick()
            panel.render(image, footer=86)
            if frame == 647:
                if not image.copy(0, 0, WIDTH, HEIGHT).save(str(folder / "preview.png")):
                    raise OSError("Could not write preview")
            draw_caption(image, panel, frame / FPS)
            encoder.stdin.write(image.constBits().asstring(image.byteCount()))
        encoder.stdin.close()
        if encoder.wait():
            raise RuntimeError("Video encoding failed")
    if cell.recoveries != 1 or cell.alarm or len(cell.records) < 4:
        raise RuntimeError("Demonstration did not complete")
    app.processEvents()
