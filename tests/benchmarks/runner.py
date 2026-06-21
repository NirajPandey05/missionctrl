"""Benchmark runner: drives missionctrl CLI through six deterministic scenarios.

Each scenario:
  - creates an isolated temp directory
  - generates a plan.md and calls missionctrl init
  - simulates agent work via missionctrl transition / verify commands
  - collects timing + outcome metrics
  - returns a ScenarioResult

No AI calls are made — agent responses are scripted. This validates the harness
mechanics (state machine, manifest I/O, recovery, dependency resolution, guards)
under controlled conditions.
"""
from __future__ import annotations

import json
import os
import re
import shlex
import shutil
import subprocess
import tempfile
import time
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from .report import ScenarioResult


# ── Low-level CLI driver ───────────────────────────────────────────────────────

class _CLI:
    """Thin subprocess wrapper for missionctrl commands.

    cmd may be a bare executable name ("missionctrl") or a shell-style string
    ("python /abs/path/to/missionctrl.py") — both are handled correctly.
    """

    def __init__(self, cmd: str):
        # Split so "python /path/script.py" becomes ["python", "/path/script.py"]
        self._prefix: List[str] = shlex.split(cmd)
        self.calls: int = 0
        self.total_time: float = 0.0

    def run(self, *args: str, cwd: str = ".") -> Tuple[int, str, str]:
        t0 = time.perf_counter()
        result = subprocess.run(
            self._prefix + list(args),
            capture_output=True,
            text=True,
            cwd=cwd,
        )
        elapsed = time.perf_counter() - t0
        self.calls += 1
        self.total_time += elapsed
        return result.returncode, result.stdout, result.stderr

    def reset(self):
        self.calls = 0
        self.total_time = 0.0


# ── Plan generator ─────────────────────────────────────────────────────────────

def _make_plan(tasks: List[Dict[str, Any]], mission: str = "Benchmark Mission") -> str:
    """Generate a valid plan.md for the given task specs.

    Each task spec: {"title": str, "depends_on": ["Phase N", ...]}
    """
    sections = [f"# Flight Plan: {mission}\n\n## Phases\n"]
    for i, t in enumerate(tasks):
        num = i + 1
        deps_raw = t.get("depends_on", [])
        deps = ", ".join(deps_raw) if deps_raw else "nothing"
        sections.append(
            f"\n### Phase {num}: {t['title']}\n"
            f"**Objective:** Benchmark task {num}\n"
            f"**Target files:** task_{num}.py\n"
            f"**Depends on:** {deps}\n"
            f"\n**Acceptance Criteria:**\n"
            f"- [ ] Output file task_{num}.py exists\n"
            f"- [ ] All unit tests pass\n"
            f"\n**Burn estimate:** Low\n\n---"
        )
    return "\n".join(sections)


# ── Task drivers ───────────────────────────────────────────────────────────────

def _happy_path(cli: _CLI, task_id: str, cwd: str) -> int:
    """Drive one task through the full happy path. Returns transition count."""
    transitions = 0
    for to in ("in-progress", "review", "verification"):
        code, _, err = cli.run("transition", task_id, to, "--manifest", "manifest.json", cwd=cwd)
        if code != 0:
            raise RuntimeError(f"{task_id} → {to} failed (exit {code}): {err.strip()}")
        transitions += 1
    code, _, err = cli.run("verify", task_id, "--result", "GO", "--manifest", "manifest.json", cwd=cwd)
    if code != 0:
        raise RuntimeError(f"verify {task_id} GO failed: {err.strip()}")
    code, _, err = cli.run("transition", task_id, "done", "--manifest", "manifest.json", cwd=cwd)
    if code != 0:
        raise RuntimeError(f"{task_id} → done failed: {err.strip()}")
    transitions += 1
    return transitions


def _retry_path(cli: _CLI, task_id: str, cwd: str, fail_times: int) -> Tuple[int, int]:
    """Drive a task that fails fail_times before succeeding.

    Returns (total_transitions, total_attempts).
    """
    transitions = 0
    attempts = 0

    # pending → in-progress (first entry)
    code, _, err = cli.run("transition", task_id, "in-progress", "--manifest", "manifest.json", cwd=cwd)
    if code != 0:
        raise RuntimeError(f"{task_id} initial in-progress failed: {err.strip()}")
    transitions += 1

    for attempt in range(fail_times + 1):
        attempts += 1

        for to in ("review", "verification"):
            code, _, err = cli.run("transition", task_id, to, "--manifest", "manifest.json", cwd=cwd)
            if code != 0:
                raise RuntimeError(f"{task_id} → {to} (attempt {attempt+1}) failed: {err.strip()}")
            transitions += 1

        if attempt < fail_times:
            code, _, err = cli.run(
                "transition", task_id, "failed",
                "--failure-details", f"Simulated failure #{attempt+1}",
                "--manifest", "manifest.json",
                cwd=cwd,
            )
            if code != 0:
                raise RuntimeError(f"{task_id} → failed: {err.strip()}")
            transitions += 1

            code, _, err = cli.run("transition", task_id, "in-progress", "--manifest", "manifest.json", cwd=cwd)
            if code != 0:
                raise RuntimeError(f"{task_id} failed → in-progress: {err.strip()}")
            transitions += 1
        else:
            code, _, err = cli.run("verify", task_id, "--result", "GO", "--manifest", "manifest.json", cwd=cwd)
            if code != 0:
                raise RuntimeError(f"verify {task_id} GO failed: {err.strip()}")
            code, _, err = cli.run("transition", task_id, "done", "--manifest", "manifest.json", cwd=cwd)
            if code != 0:
                raise RuntimeError(f"{task_id} → done failed: {err.strip()}")
            transitions += 1

    return transitions, attempts


# ── Scenario implementations ───────────────────────────────────────────────────

class BenchmarkRunner:
    """Run MissionCtrl effectiveness benchmarks against a live CLI install."""

    def __init__(self, cli_cmd: str = "missionctrl"):
        self._cli = _CLI(cli_cmd)

    # ── 1. Throughput ─────────────────────────────────────────────────────────

    def run_throughput(self, num_tasks: int = 10) -> ScenarioResult:
        """N tasks through the full happy path — measures raw harness throughput."""
        name = f"Throughput ({num_tasks} tasks, happy path)"
        errors: List[str] = []
        metrics: Dict[str, Any] = {}

        tasks = [{"title": f"Task {i+1}"} for i in range(num_tasks)]

        with tempfile.TemporaryDirectory(prefix="mc_bench_tp_") as tmp:
            plan_path = os.path.join(tmp, "plan.md")
            Path(plan_path).write_text(_make_plan(tasks))

            self._cli.reset()
            t0 = time.perf_counter()

            code, _, err = self._cli.run("init", "plan.md", cwd=tmp)
            if code != 0:
                errors.append(f"init failed: {err.strip()}")
                return ScenarioResult(name, False, time.perf_counter() - t0, metrics, errors)

            total_transitions = 0
            completed = 0
            for i in range(num_tasks):
                task_id = f"task-{i+1}"
                try:
                    total_transitions += _happy_path(self._cli, task_id, tmp)
                    completed += 1
                except RuntimeError as exc:
                    errors.append(str(exc))

            duration = time.perf_counter() - t0

        completion_rate = completed / num_tasks * 100
        throughput = total_transitions / duration if duration > 0 else 0
        mean_task_ms = (duration / num_tasks * 1000) if num_tasks > 0 else 0

        metrics = {
            "completion_rate_%": round(completion_rate, 1),
            "total_transitions": total_transitions,
            "throughput_transitions_per_sec": round(throughput, 1),
            "mean_time_per_task_ms": round(mean_task_ms, 1),
            "cli_calls": self._cli.calls,
        }

        passed = completion_rate == 100.0 and not errors
        return ScenarioResult(name, passed, duration, metrics, errors)

    # ── 2. Retry Resilience ───────────────────────────────────────────────────

    def run_retry_resilience(
        self, num_tasks: int = 8, fail_times: int = 1
    ) -> ScenarioResult:
        """Tasks that each fail fail_times before succeeding — validates retry path."""
        name = f"Retry Resilience ({num_tasks} tasks, {fail_times}× failure each)"
        errors: List[str] = []

        tasks = [{"title": f"Task {i+1}"} for i in range(num_tasks)]
        # ideal transitions with no retries: (in-progress + review + verification + done) = 4 per task
        ideal_transitions = num_tasks * 4

        with tempfile.TemporaryDirectory(prefix="mc_bench_rr_") as tmp:
            Path(os.path.join(tmp, "plan.md")).write_text(_make_plan(tasks))

            self._cli.reset()
            t0 = time.perf_counter()

            code, _, err = self._cli.run("init", "plan.md", cwd=tmp)
            if code != 0:
                errors.append(f"init failed: {err.strip()}")
                return ScenarioResult(name, False, time.perf_counter() - t0, {}, errors)

            total_transitions = 0
            total_attempts = 0
            completed = 0
            for i in range(num_tasks):
                task_id = f"task-{i+1}"
                try:
                    t, a = _retry_path(self._cli, task_id, tmp, fail_times)
                    total_transitions += t
                    total_attempts += a
                    completed += 1
                except RuntimeError as exc:
                    errors.append(str(exc))

            duration = time.perf_counter() - t0

        completion_rate = completed / num_tasks * 100
        mean_attempts = total_attempts / num_tasks if num_tasks else 0
        expected_attempts = fail_times + 1
        retry_overhead_pct = (total_transitions - ideal_transitions) / ideal_transitions * 100 if ideal_transitions else 0

        metrics = {
            "completion_rate_%": round(completion_rate, 1),
            "mean_attempts_per_task": round(mean_attempts, 2),
            "expected_attempts_per_task": expected_attempts,
            "retry_overhead_%": round(retry_overhead_pct, 1),
            "total_transitions": total_transitions,
            "ideal_transitions": ideal_transitions,
        }

        passed = (
            completion_rate == 100.0
            and abs(mean_attempts - expected_attempts) < 0.01
            and not errors
        )
        return ScenarioResult(name, passed, duration, metrics, errors)

    # ── 3. Crash Recovery ─────────────────────────────────────────────────────

    def run_crash_recovery(self) -> ScenarioResult:
        """Simulate a mid-mission crash, run recover, verify and resume to done."""
        name = "Crash Recovery (task interrupted mid-flight)"
        errors: List[str] = []
        metrics: Dict[str, Any] = {}

        tasks = [
            {"title": "Stable Task"},
            {"title": "Interrupted Task", "depends_on": ["Phase 1"]},
        ]

        with tempfile.TemporaryDirectory(prefix="mc_bench_cr_") as tmp:
            Path(os.path.join(tmp, "plan.md")).write_text(_make_plan(tasks))

            self._cli.reset()
            t0 = time.perf_counter()

            # Init
            code, _, err = self._cli.run("init", "plan.md", cwd=tmp)
            if code != 0:
                errors.append(f"init failed: {err.strip()}")
                return ScenarioResult(name, False, time.perf_counter() - t0, metrics, errors)

            # Complete task-1 cleanly
            try:
                _happy_path(self._cli, "task-1", tmp)
            except RuntimeError as exc:
                errors.append(f"pre-crash setup: {exc}")
                return ScenarioResult(name, False, time.perf_counter() - t0, metrics, errors)

            # Start task-2 but "crash" after moving to in-progress
            code, _, err = self._cli.run("transition", "task-2", "in-progress", "--manifest", "manifest.json", cwd=tmp)
            if code != 0:
                errors.append(f"task-2 in-progress failed: {err.strip()}")
                return ScenarioResult(name, False, time.perf_counter() - t0, metrics, errors)

            # ── crash point: no further transitions ──

            # Verify manifest is readable and task-2 is in-progress
            manifest_path = os.path.join(tmp, "manifest.json")
            with open(manifest_path) as f:
                pre_recover = json.load(f)
            t2_pre = next((t for t in pre_recover["tasks"] if t["id"] == "task-2"), None)
            if t2_pre is None or t2_pre["status"] != "in-progress":
                errors.append(f"pre-recovery: task-2 status unexpected: {t2_pre}")

            # Run missionctrl recover
            code, stdout, err = self._cli.run(
                "recover", "--manifest", "manifest.json", "--log", "mission-log.jsonl", cwd=tmp
            )
            recover_exit_ok = code == 0
            if not recover_exit_ok:
                errors.append(f"recover exited {code}: {err.strip()}")

            # Check that manifest is still coherent after recovery
            with open(manifest_path) as f:
                post_recover = json.load(f)
            t1_post = next((t for t in post_recover["tasks"] if t["id"] == "task-1"), None)
            t2_post = next((t for t in post_recover["tasks"] if t["id"] == "task-2"), None)

            t1_intact = t1_post is not None and t1_post["status"] == "done"
            t2_intact = t2_post is not None and t2_post["status"] == "in-progress"
            if not t1_intact:
                errors.append(f"post-recovery: task-1 expected done, got {t1_post}")
            if not t2_intact:
                errors.append(f"post-recovery: task-2 expected in-progress, got {t2_post}")

            # Resume task-2 through to done
            resume_ok = False
            try:
                _happy_path.__doc__  # just a reference; actual call below
                for to in ("review", "verification"):
                    code, _, err = self._cli.run("transition", "task-2", to, "--manifest", "manifest.json", cwd=tmp)
                    if code != 0:
                        raise RuntimeError(f"task-2 → {to}: {err.strip()}")
                self._cli.run("verify", "task-2", "--result", "GO", "--manifest", "manifest.json", cwd=tmp)
                code, _, err = self._cli.run("transition", "task-2", "done", "--manifest", "manifest.json", cwd=tmp)
                if code != 0:
                    raise RuntimeError(f"task-2 → done: {err.strip()}")
                resume_ok = True
            except RuntimeError as exc:
                errors.append(f"resume: {exc}")

            duration = time.perf_counter() - t0

            # Final manifest check
            with open(manifest_path) as f:
                final = json.load(f)
            final_statuses = {t["id"]: t["status"] for t in final["tasks"]}

        metrics = {
            "recover_exit_0": recover_exit_ok,
            "task1_intact_after_recover": t1_intact,
            "task2_resumable": t2_intact,
            "resume_to_done_ok": resume_ok,
            "final_statuses": str(final_statuses),
        }

        passed = recover_exit_ok and t1_intact and t2_intact and resume_ok and not errors
        return ScenarioResult(name, passed, duration, metrics, errors)

    # ── 4. Dependency Resolution ───────────────────────────────────────────────

    def run_dependency_resolution(self) -> ScenarioResult:
        """Verify missionctrl levels correctly assigns a non-trivial DAG."""
        name = "Dependency Resolution (5-task DAG, 3 levels)"
        errors: List[str] = []

        # DAG:  A(1)──┐        Level 0: task-1, task-2
        #              ├──C(3)──┐
        #       B(2)──┐         ├──E(5)   Level 1: task-3, task-4
        #              └──D(4)──┘         Level 2: task-5
        tasks = [
            {"title": "Alpha"},                                 # task-1, Level 0
            {"title": "Beta"},                                  # task-2, Level 0
            {"title": "Gamma", "depends_on": ["Phase 1"]},     # task-3, Level 1
            {"title": "Delta", "depends_on": ["Phase 1", "Phase 2"]},  # task-4, Level 1
            {"title": "Epsilon", "depends_on": ["Phase 3", "Phase 4"]},  # task-5, Level 2
        ]

        expected_levels = {
            "task-1": 0,
            "task-2": 0,
            "task-3": 1,
            "task-4": 1,
            "task-5": 2,
        }

        with tempfile.TemporaryDirectory(prefix="mc_bench_dr_") as tmp:
            Path(os.path.join(tmp, "plan.md")).write_text(_make_plan(tasks))

            self._cli.reset()
            t0 = time.perf_counter()

            code, _, err = self._cli.run("init", "plan.md", cwd=tmp)
            if code != 0:
                errors.append(f"init failed: {err.strip()}")
                return ScenarioResult(name, False, time.perf_counter() - t0, {}, errors)

            code, stdout, err = self._cli.run("levels", "--manifest", "manifest.json", cwd=tmp)
            if code != 0:
                errors.append(f"levels command failed: {err.strip()}")
                return ScenarioResult(name, False, time.perf_counter() - t0, {}, errors)

            duration = time.perf_counter() - t0

        # Parse output: "Level N (run in parallel…):" followed by "  task-X …"
        observed_levels: Dict[str, int] = {}
        current_level: Optional[int] = None
        for line in stdout.splitlines():
            level_m = re.match(r"\s+Level\s+(\d+)", line)
            if level_m:
                current_level = int(level_m.group(1))
                continue
            task_m = re.match(r"\s+(task-\d+)", line)
            if task_m and current_level is not None:
                observed_levels[task_m.group(1)] = current_level

        correct = 0
        total_tasks = len(expected_levels)
        for tid, exp_lvl in expected_levels.items():
            obs = observed_levels.get(tid)
            if obs == exp_lvl:
                correct += 1
            else:
                errors.append(f"{tid}: expected level {exp_lvl}, got {obs}")

        accuracy_pct = correct / total_tasks * 100

        metrics = {
            "tasks_evaluated": total_tasks,
            "correct_level_assignments": correct,
            "accuracy_%": round(accuracy_pct, 1),
            "expected_levels": str(expected_levels),
            "observed_levels": str(observed_levels),
        }

        passed = accuracy_pct == 100.0 and not errors
        return ScenarioResult(name, passed, duration, metrics, errors)

    # ── 5. Scale ─────────────────────────────────────────────────────────────

    def run_scale(self, num_tasks: int = 30) -> ScenarioResult:
        """Run N tasks through the happy path — reveals manifest I/O degradation."""
        name = f"Scale ({num_tasks} tasks, stress test)"
        errors: List[str] = []

        tasks = [{"title": f"Scale Task {i+1}"} for i in range(num_tasks)]

        with tempfile.TemporaryDirectory(prefix="mc_bench_sc_") as tmp:
            Path(os.path.join(tmp, "plan.md")).write_text(_make_plan(tasks))

            self._cli.reset()
            t0 = time.perf_counter()

            code, _, err = self._cli.run("init", "plan.md", cwd=tmp)
            if code != 0:
                errors.append(f"init failed: {err.strip()}")
                return ScenarioResult(name, False, time.perf_counter() - t0, {}, errors)

            # Track time for first vs last 10% to detect degradation
            task_times: List[float] = []
            completed = 0
            for i in range(num_tasks):
                task_id = f"task-{i+1}"
                ts = time.perf_counter()
                try:
                    _happy_path(self._cli, task_id, tmp)
                    completed += 1
                except RuntimeError as exc:
                    errors.append(str(exc))
                task_times.append(time.perf_counter() - ts)

            duration = time.perf_counter() - t0

        completion_rate = completed / num_tasks * 100
        mean_task_ms = sum(task_times) / len(task_times) * 1000 if task_times else 0

        # Degradation: compare first 10% vs last 10%
        slice_n = max(1, num_tasks // 10)
        first_mean = sum(task_times[:slice_n]) / slice_n * 1000
        last_mean = sum(task_times[-slice_n:]) / slice_n * 1000
        degradation_pct = (last_mean - first_mean) / first_mean * 100 if first_mean > 0 else 0

        metrics = {
            "completion_rate_%": round(completion_rate, 1),
            "mean_time_per_task_ms": round(mean_task_ms, 1),
            "first_decile_mean_ms": round(first_mean, 1),
            "last_decile_mean_ms": round(last_mean, 1),
            "degradation_%": round(degradation_pct, 1),
            "total_cli_calls": self._cli.calls,
        }

        passed = completion_rate == 100.0 and not errors
        return ScenarioResult(name, passed, duration, metrics, errors)

    # ── 6. Guard Accuracy ─────────────────────────────────────────────────────

    def run_guard_accuracy(self) -> ScenarioResult:
        """Attempt a battery of invalid transitions — all must be rejected (exit 3)."""
        name = "Guard Accuracy (invalid transitions rejected)"
        errors: List[str] = []

        invalid_cases = [
            # (from_status_reached_via, target_transition)
            # We'll probe a fresh task-1 at various points
            ("pending",       "done"),
            ("pending",       "review"),
            ("pending",       "failed"),
            ("pending",       "verification"),
            ("pending",       "awaiting-user-input"),
            ("in-progress",   "pending"),
            ("in-progress",   "done"),
            ("in-progress",   "failed"),
            ("in-progress",   "awaiting-user-input"),
            ("review",        "in-progress"),
            ("review",        "done"),
            ("review",        "pending"),
            ("review",        "failed"),
            ("verification",  "in-progress"),
            ("verification",  "review"),
            ("verification",  "pending"),
        ]

        tasks = [{"title": "Guard Test Task"}]

        with tempfile.TemporaryDirectory(prefix="mc_bench_ga_") as tmp:
            self._cli.reset()
            t0 = time.perf_counter()

            rejected = 0
            wrong_code = 0
            accepted = 0

            for from_status, bad_target in invalid_cases:
                # Re-init for a clean slate each time
                Path(os.path.join(tmp, "plan.md")).write_text(_make_plan(tasks))
                code, _, _ = self._cli.run("init", "plan.md", cwd=tmp)
                if code != 0:
                    errors.append(f"init failed for case {from_status}→{bad_target}")
                    continue

                # Advance task-1 to the required from_status
                advance_map = {
                    "pending":       [],
                    "in-progress":   ["in-progress"],
                    "review":        ["in-progress", "review"],
                    "verification":  ["in-progress", "review", "verification"],
                }
                for step in advance_map.get(from_status, []):
                    self._cli.run("transition", "task-1", step, "--manifest", "manifest.json", cwd=tmp)

                # Attempt the invalid transition
                code, _, _ = self._cli.run(
                    "transition", "task-1", bad_target, "--manifest", "manifest.json", cwd=tmp
                )
                if code in (1, 3):  # CLI uses exit 1 (validation) or 3 (invalid transition)
                    rejected += 1
                elif code == 0:
                    accepted += 1
                    errors.append(f"ACCEPTED invalid transition {from_status} → {bad_target}")
                else:
                    wrong_code += 1
                    errors.append(
                        f"{from_status} → {bad_target}: exit {code} (expected 1 or 3)"
                    )

            # Also verify done is blocked without GO
            Path(os.path.join(tmp, "plan.md")).write_text(_make_plan(tasks))
            self._cli.run("init", "plan.md", cwd=tmp)
            for step in ("in-progress", "review", "verification"):
                self._cli.run("transition", "task-1", step, "--manifest", "manifest.json", cwd=tmp)
            code, _, _ = self._cli.run("transition", "task-1", "done", "--manifest", "manifest.json", cwd=tmp)
            total_cases = len(invalid_cases) + 1
            if code in (1, 3):
                rejected += 1
            else:
                accepted += 1
                errors.append("done-without-GO was not rejected")

            duration = time.perf_counter() - t0

        rejection_rate = rejected / total_cases * 100

        metrics = {
            "total_invalid_cases": total_cases,
            "correctly_rejected": rejected,
            "incorrectly_accepted": accepted,
            "wrong_exit_code": wrong_code,
            "rejection_rate_%": round(rejection_rate, 1),
        }

        passed = rejection_rate == 100.0 and not errors
        return ScenarioResult(name, passed, duration, metrics, errors)

    # ── Run all ───────────────────────────────────────────────────────────────

    def run_all(
        self,
        throughput_tasks: int = 10,
        retry_tasks: int = 8,
        retry_fail_times: int = 1,
        scale_tasks: int = 30,
    ) -> List[ScenarioResult]:
        scenarios = [
            lambda: self.run_throughput(throughput_tasks),
            lambda: self.run_retry_resilience(retry_tasks, retry_fail_times),
            lambda: self.run_crash_recovery(),
            lambda: self.run_dependency_resolution(),
            lambda: self.run_scale(scale_tasks),
            lambda: self.run_guard_accuracy(),
        ]
        results = []
        for scenario in scenarios:
            try:
                result = scenario()
            except Exception as exc:
                result = ScenarioResult(
                    name="(unexpected error)",
                    passed=False,
                    duration_sec=0.0,
                    metrics={},
                    errors=[str(exc)],
                )
            results.append(result)
        return results
