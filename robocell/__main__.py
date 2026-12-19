import argparse
import json


def main():
    parser = argparse.ArgumentParser(prog="python3 -m robocell", description="RoboCell-X simulation")
    commands = parser.add_subparsers(dest="action")
    run = commands.add_parser("run", help="open the operator dashboard")
    run.add_argument("--seed", type=int, default=1)
    run.add_argument("--ros", action="store_true", help="publish ROS 2 telemetry and accept simulated commands")
    batch = commands.add_parser("benchmark", help="run a headless shift and export metrics")
    batch.add_argument("--cycles", type=int, default=100)
    batch.add_argument("--seed", type=int, default=7)
    batch.add_argument("--out", default="runs/benchmark")
    video = commands.add_parser("record", help="render a narrated-by-caption demonstration with FFmpeg")
    video.add_argument("--out", default="runs/demo")
    args = parser.parse_args()
    if getattr(args, "seed", 0) < 0:
        parser.error("seed must be non-negative")
    if args.action == "benchmark":
        from .report import export, run_batch
        if args.cycles <= 0:
            parser.error("cycles must be positive")
        metrics = export(run_batch(args.cycles, args.seed), args.out)
        print(json.dumps(metrics, indent=2))
        return int(bool(metrics["false_accepts"] or metrics["false_rejects"]))
    if args.action == "record":
        from .record import record
        record(args.out)
        return 0
    from .desktop import run
    if args.action == "run":
        return run(args.seed, args.ros)
    return run(1)


if __name__ == "__main__":
    raise SystemExit(main())
