"""Crash recovery by cross-referencing mission-log.jsonl and manifest.json."""

import os
from .log import read_log
from .manifest import read_manifest, find_task


def recover(manifest_path: str, log_path: str) -> dict:
    """Reconstruct mission state from log + manifest cross-reference.

    Returns a dict with:
        completed_tasks: list of task IDs with task_completed events
        in_progress_task: task ID started but not completed (or None)
        awaiting_input_task: task ID awaiting user input (or None)
        interrupted_step: last step_entered without step_completed (or None)
        inconsistencies: list of human-readable discrepancy strings
    """
    log_exists = os.path.exists(log_path)
    manifest_exists = os.path.exists(manifest_path)

    if not log_exists and not manifest_exists:
        return {
            "completed_tasks": [],
            "in_progress_task": None,
            "awaiting_input_task": None,
            "interrupted_step": None,
            "inconsistencies": ["No log or manifest found — fresh mission"],
        }

    events = read_log(log_path) if log_exists else []

    # Build state from log
    completed_in_log = set()
    started_in_log = set()
    user_input_requested = set()
    user_input_received = set()
    step_entered = {}   # task_id -> step name
    step_completed = {} # task_id -> set of steps

    for ev in events:
        etype = ev.get("event")
        tid = ev.get("task_id")
        if etype == "task_completed":
            completed_in_log.add(tid)
        elif etype == "task_started":
            started_in_log.add(tid)
        elif etype == "user_input_requested":
            user_input_requested.add(tid)
        elif etype == "user_input_received":
            user_input_received.add(tid)
        elif etype == "step_entered" and tid:
            step_entered[tid] = ev.get("step")
        elif etype == "step_completed" and tid:
            if tid not in step_completed:
                step_completed[tid] = set()
            step_completed[tid].add(ev.get("step"))

    in_progress = started_in_log - completed_in_log
    awaiting = user_input_requested - user_input_received

    # Find interrupted step
    interrupted_step = None
    for tid, step in step_entered.items():
        if tid not in step_completed or step not in step_completed.get(tid, set()):
            interrupted_step = {"task_id": tid, "step": step}

    # Cross-reference with manifest
    inconsistencies = []
    if manifest_exists:
        try:
            manifest = read_manifest(manifest_path)
            for task in manifest.get("tasks", []):
                tid = task["id"]
                manifest_status = task["status"]
                if tid in completed_in_log and manifest_status != "done":
                    inconsistencies.append(
                        f"Task {tid}: log says completed but manifest says '{manifest_status}'"
                    )
                if tid in in_progress and manifest_status not in ("in-progress", "review", "verification", "failed"):
                    inconsistencies.append(
                        f"Task {tid}: log says in-progress but manifest says '{manifest_status}'"
                    )
        except Exception as e:
            inconsistencies.append(f"Could not read manifest: {e}")

    return {
        "completed_tasks": sorted(completed_in_log),
        "in_progress_task": next(iter(in_progress - awaiting), None),
        "awaiting_input_task": next(iter(awaiting), None),
        "interrupted_step": interrupted_step,
        "inconsistencies": inconsistencies,
    }
