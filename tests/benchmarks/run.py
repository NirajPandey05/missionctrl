#!/usr/bin/env python3
"""MissionCtrl Effectiveness Benchmark — entry point.

Usage:
    python -m tests.benchmarks.run                     # run all, text report
    python -m tests.benchmarks.run --json              # JSON output
    python -m tests.benchmarks.run --scenario throughput
    python -m tests.benchmarks.run --cli /path/to/missionctrl
    python -m tests.benchmarks.run --scale-tasks 50

Available scenarios:
    throughput            Raw harness throughput (happy path)
    retry_resilience      Retry/failure path correctness
    crash_recovery        Crash + recover + resume
    dependency_resolution DAG level assignment accuracy
    scale                 Manifest I/O under load
    guard_accuracy        Invalid transition rejection rate
"""
from __future__ import annotations

import argparse
import subprocess
import sys
import os

# Allow running as `python tests/benchmarks/run.py` or `python -m tests.benchmarks.run`
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", ".."))

from tests.benchmarks.runner import BenchmarkRunner
from tests.benchmarks.report import format_report, format_json

SCENARIOS = {
    "throughput":            "run_throughput",
    "retry_resilience":      "run_retry_resilience",
    "crash_recovery":        "run_crash_recovery",
    "dependency_resolution": "run_dependency_resolution",
    "scale":                 "run_scale",
    "guard_accuracy":        "run_guard_accuracy",
}


def _get_cli_version(cli_cmd: str) -> str:
    try:
        result = subprocess.run(
            [cli_cmd, "--version"], capture_output=True, text=True, timeout=5
        )
        return result.stdout.strip() or result.stderr.strip() or "unknown"
    except Exception:
        return "unknown"


def main() -> int:
    parser = argparse.ArgumentParser(
        description="MissionCtrl harness effectiveness benchmarks",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=__doc__,
    )
    parser.add_argument(
        "--cli",
        default="missionctrl",
        metavar="CMD",
        help="missionctrl CLI command to benchmark (default: missionctrl)",
    )
    parser.add_argument(
        "--scenario",
        choices=list(SCENARIOS.keys()),
        metavar="NAME",
        help=f"Run a single scenario. Choices: {', '.join(SCENARIOS)}",
    )
    parser.add_argument(
        "--json",
        action="store_true",
        help="Emit machine-readable JSON instead of human-readable text",
    )
    parser.add_argument(
        "--throughput-tasks",
        type=int,
        default=10,
        metavar="N",
        help="Number of tasks for throughput scenario (default: 10)",
    )
    parser.add_argument(
        "--retry-tasks",
        type=int,
        default=8,
        metavar="N",
        help="Number of tasks for retry_resilience scenario (default: 8)",
    )
    parser.add_argument(
        "--retry-fail-times",
        type=int,
        default=1,
        metavar="K",
        help="How many times each task fails before succeeding (default: 1)",
    )
    parser.add_argument(
        "--scale-tasks",
        type=int,
        default=30,
        metavar="N",
        help="Number of tasks for scale scenario (default: 30)",
    )

    args = parser.parse_args()

    runner = BenchmarkRunner(cli_cmd=args.cli)

    if args.scenario:
        method_name = SCENARIOS[args.scenario]
        method = getattr(runner, method_name)
        # Pass size params where relevant
        if args.scenario == "throughput":
            results = [method(args.throughput_tasks)]
        elif args.scenario == "retry_resilience":
            results = [method(args.retry_tasks, args.retry_fail_times)]
        elif args.scenario == "scale":
            results = [method(args.scale_tasks)]
        else:
            results = [method()]
    else:
        results = runner.run_all(
            throughput_tasks=args.throughput_tasks,
            retry_tasks=args.retry_tasks,
            retry_fail_times=args.retry_fail_times,
            scale_tasks=args.scale_tasks,
        )

    if args.json:
        print(format_json(results))
    else:
        print(format_report(results, cli_cmd=args.cli))

    all_passed = all(r.passed for r in results)
    return 0 if all_passed else 1


if __name__ == "__main__":
    sys.exit(main())
