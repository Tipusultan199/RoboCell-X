# RoboCell-X

**A vision-guided SCARA workcell that inspects machined flanges, sorts defects and verifies each landing in simulation.**

[Watch the 28-second demo](docs/demo.mp4) · [Inspect all 100 cycles](docs/benchmark/cycles.csv) · [Read the engineering notes](docs/engineering.md) · [Demo walkthrough](docs/walkthrough.md)

[![Simulated SCARA sorting a good flange and a flange with a missing bore](docs/workcell.gif)](docs/demo.mp4)

Parts arrive up to 14 mm off center on each axis. The robot has a 5 mm pickup radius. In one 100-part experiment, a fixed target fell within that radius **6 times**. An OpenCV estimate fell within it **100 times**. The simulation physically executed the vision-guided picks. The fixed-target comparison uses those same observed part positions.

## Run locally

Open `docs/index.html` in a browser for the video, chapter controls and experiment results. The page runs directly from disk. Keep its neighboring files together.

With the dependencies installed, start the interactive simulator from the project root.

```bash
python3 -m robocell
```

For a fresh Linux environment with Python 3.10 or 3.11, create an isolated environment first. The desktop uses Qt and requires a graphical session. The benchmark works without a display.

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python -m robocell run --seed 1
```

No hardware, vendor SDK, GPU, network connection or ROS installation is required during a standalone run. The fresh environment uses one headless OpenCV package for image processing. Qt draws the interface separately.

## Try the controls

The default seed starts with a conforming flange, a missing bore and an offset bore. Watch the inspection overlay, bore count and radial deviation. The part counter increments only after a verified placement and retraction.

| Control | Behavior |
| --- | --- |
| Space / Pause | Pause or resume the simulation clock |
| Period / Step | Advance a paused simulation by 100 ms |
| T / View | Switch between isometric and overhead projections |
| 1×, 2×, 4× | Change requested playback speed, keeping the physics timestep fixed |
| C / Camera | Arm or cancel a one-shot blackout on the next scan |
| V / Vacuum | Arm or cancel a failed seal on the next grip attempt |
| G / Guard | Latch a simulated access-guard stop immediately |
| R / Reset interlock | Clear a recoverable fault, leaving motion paused |
| Export CSV | Write completed cycles and summary JSON to a new folder under `runs/` |

**Try a failure.** Press V during indexing. The robot descends, fails to seal and holds position. Press R, observe the paused state, then press Space. It retries the same part without incrementing the count twice. For an invalid target, lost payload, motion timeout or failed landing, the controller holds the fault until the simulator is restarted.

## Measured results

This snapshot comes from the [seed 7 benchmark](docs/benchmark/summary.json), separate from the fault demonstration.

| Measure | Simulation result |
| --- | ---: |
| Completed cycles | 100 |
| Conforming parts / missing bore / offset bore | 71 / 12 / 17 |
| False accepts / false rejects | 0 / 0 |
| Median center error, fixed / vision | 12.4234 / 0.3165 mm |
| 95th percentile / maximum landing error | 0.5384 / 0.5906 mm |
| Mean cycle time | 5.885 simulated seconds |
| Nominal rate | 611.7 parts per simulated hour |

The nominal rate includes indexing, inspection, motion, settling and retraction. It excludes operator downtime and physical replenishment. These results apply to the synthetic test distribution. They do not establish real-world accuracy, production throughput or machine safety.

## Reproduce and test

```bash
python3 -m unittest discover -s tests -v
python3 -m robocell benchmark --seed 7 --cycles 100 --out runs/benchmark
python3 -m robocell record --out runs/demo
```

The recorder requires FFmpeg with libx264. It renders the actual dashboard offscreen, injects a vacuum fault and writes a captioned MP4 plus a PNG. The benchmark writes `cycles.csv` and `summary.json`. It exits unsuccessfully on a routing error, latched alarm or per-part timeout. Choose a fresh output directory to preserve earlier results.

The Python suite exercises vision under synthetic noise, invalid frames, joint limits, motion profiles, payload retention, interlocks, operator actions, exports and repeatability. The ROS serialization test runs when ROS 2 is sourced. Optional C++ and live DDS checks are in the [ROS integration guide](docs/engineering.md#ros-2-integration).

Docker can run the same benchmark in a headless container.

```bash
docker build -t robocell-x .
docker run --rm -v "$PWD/results:/results" robocell-x
```

The [CI workflow](.github/workflows/verify.yml) defines a Docker benchmark and a separate ROS 2 Humble build, GoogleTest suite and live middleware smoke test.

## Implementation

| Layer | Source |
| --- | --- |
| Gravity, contact, joint dynamics and switchable vacuum weld | [MuJoCo model](robocell/scene.xml) |
| Orthographic sensor, noise, contours and radial inspection | [OpenCV pipeline](robocell/vision.py) |
| Inverse kinematics and bounded quintic commands | [Motion controller](robocell/motion.py) |
| Interlocks and 100 Hz sequence | [Cell supervisor](robocell/cell.py) |
| Desktop HMI and measured poses | [Panel](robocell/panel.py) and [scene](robocell/scene.py) |
| ROS 2 messages and simulated command services | [Python bridge](robocell/ros.py) |
| Independent FK and stale-message detection | [C++17 observer](ros2/robocell_observer/src/observer.cpp) |

The design uses a purpose-built SCARA and a fixed transfer height for this constrained task. See the [engineering notes](docs/engineering.md) for the model assumptions, benchmark definitions and limitations.
