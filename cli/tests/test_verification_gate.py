"""Tests for the FlightCheck-GO gate on the 'done' transition.

Covers the state_machine guard (unit) and the end-to-end CLI behaviour: a task can
only reach 'done' after a GO is recorded via `verify`, and a stale GO from a prior
attempt is cleared when the task re-enters 'in-progress'.
"""
import sys, os, json
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import pytest
from lib.state_machine import (
    check_done_guard, verification_result_value, InvalidTransitionError,
)
from lib.manifest import write_manifest, read_manifest, find_task
import missionctrl as mc


# ── Unit: the guard itself ──────────────────────────────────────────────────────

def test_value_normalizes_string_and_object():
    assert verification_result_value({"verification_result": "go"}) == "GO"
    assert verification_result_value({"verification_result": "NO_GO"}) == "NO-GO"
    assert verification_result_value({"verification_result": {"result": "GO"}}) == "GO"
    assert verification_result_value({"verification_result": None}) is None
    assert verification_result_value({}) is None


def test_guard_passes_only_on_go():
    check_done_guard({"verification_result": {"result": "GO"}})  # must not raise
    for bad in (None, {"result": "NO-GO"}, "NO-GO"):
        with pytest.raises(InvalidTransitionError, match="FlightCheck GO"):
            check_done_guard({"verification_result": bad})


# ── Integration: drive the real CLI entry point ─────────────────────────────────

def _make_manifest(tmp_path):
    task = {
        "id": "task-1", "title": "T", "description": "d", "phase": 1,
        "status": "pending", "depends_on": [],
        "acceptance_criteria": ["c1", "c2"], "assigned_agent": "Booster-subagent",
        "attempt_count": 0, "verification_result": None, "user_guidance": None,
        "failure_log": [], "history": [],
    }
    path = str(tmp_path / "manifest.json")
    write_manifest(path, {"mission": "M", "plan_source": "p", "created_at": "t",
                          "updated_at": "t", "tasks": [task]})
    return path


def _run(monkeypatch, argv):
    monkeypatch.setattr(sys, "argv", ["missionctrl"] + argv)
    with pytest.raises(SystemExit) as e:
        mc.main()
    return e.value.code


def _to_verification(monkeypatch, m):
    for to in ("in-progress", "review", "verification"):
        assert _run(monkeypatch, ["transition", "task-1", to, "--manifest", m]) == 0


def test_done_blocked_without_go(tmp_path, monkeypatch):
    m = _make_manifest(tmp_path)
    _to_verification(monkeypatch, m)
    # No GO recorded → done must be refused with the invalid-transition exit code.
    assert _run(monkeypatch, ["transition", "task-1", "done", "--manifest", m]) == mc.EXIT_INVALID_TRANSITION
    assert find_task(read_manifest(m), "task-1")["status"] == "verification"


def test_go_allows_done(tmp_path, monkeypatch):
    m = _make_manifest(tmp_path)
    _to_verification(monkeypatch, m)
    assert _run(monkeypatch, ["verify", "task-1", "--result", "GO", "--manifest", m]) == 0
    assert _run(monkeypatch, ["transition", "task-1", "done", "--manifest", m]) == 0
    task = find_task(read_manifest(m), "task-1")
    assert task["status"] == "done"
    assert task["verification_result"]["result"] == "GO"


def test_verify_rejected_outside_verification(tmp_path, monkeypatch):
    m = _make_manifest(tmp_path)
    # Task is still 'pending' — recording a result is not allowed yet.
    assert _run(monkeypatch, ["verify", "task-1", "--result", "GO", "--manifest", m]) == mc.EXIT_VALIDATION_ERROR
    assert find_task(read_manifest(m), "task-1")["verification_result"] is None


def test_bad_result_value_rejected(tmp_path, monkeypatch):
    m = _make_manifest(tmp_path)
    _to_verification(monkeypatch, m)
    assert _run(monkeypatch, ["verify", "task-1", "--result", "MAYBE", "--manifest", m]) == mc.EXIT_VALIDATION_ERROR


def test_stale_go_cleared_on_retry(tmp_path, monkeypatch):
    m = _make_manifest(tmp_path)
    _to_verification(monkeypatch, m)
    assert _run(monkeypatch, ["verify", "task-1", "--result", "GO", "--manifest", m]) == 0
    # Instead of going done, the cycle fails and retries.
    assert _run(monkeypatch, ["transition", "task-1", "failed", "--manifest", m]) == 0
    assert _run(monkeypatch, ["transition", "task-1", "in-progress", "--manifest", m]) == 0
    # Re-entering in-progress must have wiped the prior GO.
    assert find_task(read_manifest(m), "task-1")["verification_result"] is None
    # And done is blocked again until a fresh GO is recorded.
    assert _run(monkeypatch, ["transition", "task-1", "review", "--manifest", m]) == 0
    assert _run(monkeypatch, ["transition", "task-1", "verification", "--manifest", m]) == 0
    assert _run(monkeypatch, ["transition", "task-1", "done", "--manifest", m]) == mc.EXIT_INVALID_TRANSITION
