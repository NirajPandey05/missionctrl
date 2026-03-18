"""Tests for recovery.py — clean/truncated/missing log cases."""
import sys, os, json
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import pytest
from lib.recovery import recover
from lib.log import append_event
from lib.manifest import write_manifest


def _write_manifest(path, tasks_statuses):
    tasks = []
    for i, (tid, status) in enumerate(tasks_statuses.items()):
        tasks.append({
            "id": tid, "title": f"Task {i+1}", "description": "test",
            "phase": 1, "status": status, "depends_on": [],
            "acceptance_criteria": ["A", "B"], "assigned_agent": "Booster-subagent",
            "attempt_count": 0, "verification_result": None,
            "user_guidance": None, "failure_log": [], "history": [],
        })
    manifest = {
        "mission": "Test", "plan_source": "plan.md",
        "created_at": "2026-01-01T00:00:00Z",
        "updated_at": "2026-01-01T00:00:00Z",
        "tasks": tasks,
    }
    write_manifest(path, manifest)


def test_no_log_no_manifest(tmp_path):
    state = recover(
        str(tmp_path / "manifest.json"),
        str(tmp_path / "mission-log.jsonl"),
    )
    assert state["completed_tasks"] == []
    assert state["in_progress_task"] is None


def test_clean_log(tmp_path):
    log_path = str(tmp_path / "mission-log.jsonl")
    manifest_path = str(tmp_path / "manifest.json")
    _write_manifest(manifest_path, {"task-1": "done", "task-2": "in-progress"})

    append_event(log_path, "task_started", "task-1")
    append_event(log_path, "task_completed", "task-1")
    append_event(log_path, "task_started", "task-2")

    state = recover(manifest_path, log_path)
    assert "task-1" in state["completed_tasks"]
    assert state["in_progress_task"] == "task-2"


def test_truncated_log(tmp_path):
    """A truncated (malformed last line) log should not crash recovery."""
    log_path = str(tmp_path / "mission-log.jsonl")
    manifest_path = str(tmp_path / "manifest.json")
    _write_manifest(manifest_path, {"task-1": "done"})

    append_event(log_path, "task_started", "task-1")
    append_event(log_path, "task_completed", "task-1")

    # Simulate crash: append partial line
    with open(log_path, "a") as f:
        f.write('{"event":"task_started","ts":"2026')  # truncated

    state = recover(manifest_path, log_path)
    assert "task-1" in state["completed_tasks"]


def test_awaiting_input(tmp_path):
    log_path = str(tmp_path / "mission-log.jsonl")
    manifest_path = str(tmp_path / "manifest.json")
    _write_manifest(manifest_path, {"task-1": "awaiting-user-input"})

    append_event(log_path, "task_started", "task-1")
    append_event(log_path, "user_input_requested", "task-1")

    state = recover(manifest_path, log_path)
    assert state["awaiting_input_task"] == "task-1"
    assert state["in_progress_task"] is None


def test_interrupted_step(tmp_path):
    log_path = str(tmp_path / "mission-log.jsonl")
    manifest_path = str(tmp_path / "manifest.json")
    _write_manifest(manifest_path, {"task-1": "in-progress"})

    append_event(log_path, "task_started", "task-1")
    append_event(log_path, "step_entered", "task-1", {"step": "boost"})
    # step_completed never written (crash)

    state = recover(manifest_path, log_path)
    assert state["interrupted_step"] == {"task_id": "task-1", "step": "boost"}
