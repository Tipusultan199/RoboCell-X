# Engineering notes

## System boundary

RoboCell-X is a single-cell simulator. There is no interface to a real robot, PLC, fieldbus, gripper or safety circuit. The controller owns one part at a time. The desktop, headless benchmark, video recorder and optional ROS bridge all use the same `Cell` class.

```mermaid
flowchart LR
    Stock[Seeded flange and shuttle] --> Plant[MuJoCo 500 Hz]
    Plant -->|pose at scan| Camera[Synthetic mono camera]
    Camera -->|256 × 256 pixels| Inspect[OpenCV metrology]
    Inspect -->|center and verdict| PLC[Supervisor 100 Hz]
    PLC -->|joint setpoints and seal| Plant
    Plant -->|pose and velocity| PLC
    PLC --> App[Qt panel and CSV]
    PLC --> ROS[ROS 2 bridge]
    ROS -->|paired joint and pose samples| Check[C++ observer]
    ROS -->|simulated commands| PLC
```

## What the model solves

- **Conveyor.** A position-controlled shuttle moves 520 mm. The flange rides on the moving support through friction. Its initial center varies independently on both axes within ±14 mm. The virtual feeder clears the previous part and resets the shuttle at the cycle boundary.
- **Sensor.** A top-down grayscale renderer uses the measured part position, a sampled bore pattern, a lighting gradient, Gaussian noise and blur. The classifier receives only pixels. Ground truth enters scoring and sensor generation. The controller uses the measured bore pattern for routing.
- **Calibration.** The optical center at pixel (128, 128) maps to (−0.32, −0.25) m in `cell_world`. The scale is 1200 px/m and image rows increase toward negative world Y. A missing or clipped silhouette inhibits pickup. Child contours with the expected hole area count as bores. A pass requires six bores, each within 2.5 mm of a nominal 44 mm radius.
- **Motion.** A planar shoulder and elbow have 400 mm and 360 mm links. For a target relative to the base, the law of cosines gives the positive elbow solution. The shoulder is the bearing minus the wrist triangle angle. The final rotary axis cancels the sum of both angles to maintain yaw. A vertical prismatic axis supplies the pick and place stroke. Singular, unreachable and out-of-range targets are rejected.
- **Timing.** Each control interval contains five 2 ms physics steps. With normalized time `u`, each joint follows `10u³ − 15u⁴ + 6u⁵`. Segment duration is the maximum across axes of `1.875 |Δq| / vmax` and `sqrt((10 / √3) |Δq| / amax)`, with a 180 ms minimum. This bounds commanded velocity and acceleration. Position servos and measured settling determine completion.
- **Grasp.** A seal is accepted only within 5 mm laterally and 2 mm vertically. The simulated weld stores the current relative transform so the part retains its pickup offset. It stays attached through transfer. A simulated leak blocks engagement. Release deactivates the constraint 3 mm above nominal contact.
- **Landing.** After a 220 ms settling interval, the measured center must lie within 4 mm of the commanded tray center, within 1 mm of the expected resting height and below 10 mm/s translational speed. A verified cycle is recorded after retraction.

## Fault policy

| Condition | Response | Recovery |
| --- | --- | --- |
| Invalid frame | Hold scan | Reset, start, re-acquire |
| No seal after 450 ms | Inhibit lift | Reset, start, retry grip |
| Simulated guard opens | Freeze the model and retain phase | Reset, then start |
| Axis fails to settle within 550 ms beyond plan | Stop sequence | Investigate and restart |
| Invalid target, dropped payload or failed landing | Withhold cycle credit | Investigate and restart |

Reset never starts motion. Guard and camera commands simulate conditions in software. They do not actuate devices. Fault holds and manual pauses freeze simulation time, so recovery wall time is excluded from cycle metrics.

## Experiment design

Seed 7 produces a mixed 100-part shift. Each draw selects good, missing-bore or offset-bore stock with probabilities 0.70, 0.15 and 0.15. The offset defect moves one bore radially by 9 mm. The generated noise and random offset vary per part. The exact sample counts need not match the generation probabilities.

At inspection, two candidate centers are scored against the same simulated position. The fixed candidate is the optical center in world coordinates. The other comes from the contour fit. Both errors are Euclidean XY distances. The 5 mm comparison evaluates geometry alone. Only the measured center drives the robot. Landing error is measured separately after release against the selected tray. A misclassification can have a small landing error, so the benchmark also scores the route against ground truth.

The [raw rows](benchmark/cycles.csv) include serial number, stock, verdict, reason, bore count, maximum radial error, candidate targeting errors, landing error, cycle time, cumulative time and routing correctness. The [summary](benchmark/summary.json) uses interpolated percentiles of recorded errors. The checked-in run used Python 3.10.12, MuJoCo 3.10.0, NumPy 1.26.4 and OpenCV 4.13.0 on Ubuntu 22.04. The clean-environment requirements use a single headless OpenCV wheel and NumPy 2 to satisfy its declared dependencies. Expect small numerical differences between platforms.

## ROS 2 integration

The optional transport targets ROS 2 Humble on Ubuntu 22.04. Use the matching system Python with the simulator dependencies. If using a dedicated virtual environment for ROS, create it with the matching interpreter and `--system-site-packages` so the ROS Python dependencies are visible. The desktop works independently of middleware.

Build from the project root in a ROS terminal. This writes only workspace-local build products.

```bash
source /opt/ros/humble/setup.bash
colcon build --base-paths ros2 --cmake-args -DCMAKE_BUILD_TYPE=Release
colcon test --base-paths ros2 --return-code-on-test-failure
colcon test-result --verbose
source install/setup.bash
ROS_LOCALHOST_ONLY=1 ROS_DOMAIN_ID=42 ros2 run robocell_observer observer
```

In a second terminal, run the dashboard on the same private simulation domain.

```bash
source /opt/ros/humble/setup.bash
ROS_LOCALHOST_ONLY=1 ROS_DOMAIN_ID=42 python3 -m robocell run --ros
```

In a third ROS terminal, inspect the observer and try a pause or resume.

```bash
source /opt/ros/humble/setup.bash
export ROS_LOCALHOST_ONLY=1 ROS_DOMAIN_ID=42
ros2 topic echo /robocell_x/kinematics --once
ros2 service call /robocell_x/command/pause std_srvs/srv/Trigger '{}'
ros2 service call /robocell_x/command/start std_srvs/srv/Trigger '{}'
```

For the live smoke test, leave just the observer running and replace the dashboard command with `ROS_LOCALHOST_ONLY=1 ROS_DOMAIN_ID=42 python3 -m tests.ros_live`. The test runs its own simulation, waits for at least five consistent message pairs, and checks the pause service.

All names use the `/robocell_x` namespace.

| Name | Type | Purpose |
| --- | --- | --- |
| `joint_states` | `sensor_msgs/msg/JointState` | Shoulder, elbow, slide and wrist in radians or meters |
| `tool_pose` | `geometry_msgs/msg/PoseStamped` | Measured pose of the cup in `cell_world` |
| `status` | `diagnostic_msgs/msg/DiagnosticArray` | Phase, simulation time, serial number, hold and route |
| `camera/image_raw` | `sensor_msgs/msg/Image` | One mono8 frame per attempted inspection |
| `kinematics` | `diagnostic_msgs/msg/DiagnosticArray` | C++ consistency result or stale stream |
| `command/{start,pause,guard,camera,vacuum,reset}` | `std_srvs/srv/Trigger` | Same controller commands as the panel |

The observer pairs exact ROS timestamps and looks up joints by name. It independently computes FK and checks a 1 mm position residual, 0.01 rad orientation tolerance, finite values and joint bounds. A wall-clock watchdog checks every 500 ms for a stream older than 500 ms. The bridge emits at most 20 telemetry samples per wall second, including while paused. ROS timestamps describe publication time. Simulation seconds travel in the status payload.

## Limits and next validation

The flange is a solid collision cylinder. The bores are inspection features. The synthetic camera has known scale and no lens distortion, occlusion, arbitrary tilt or calibration drift. The classifier checks bore count and radius, so an angular spacing defect alone could pass. The seal is a constrained attachment with a software gate. It does not model pneumatic pressure. Robot link collisions are disabled. The elevated transfer path assumes a clear work envelope. No general obstacle planner, industrial safety function or hard real-time guarantee is implied.

A useful follow-up experiment would sweep calibration bias and near-threshold bore offsets, then plot false accepts and false rejects by distance from the tolerance boundary.
