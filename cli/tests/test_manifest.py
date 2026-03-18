"""Tests for manifest.py — CRUD, atomic write, corruption safety."""
import sys, os, json, tempfile
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import pytest
from lib.manifest import read_manifest, write_manifest, find_task, update_task


def _sample_manifest():
    return {
        "mission": "Test Mission",
        "plan_source": "plan.md",
        "created_at": "2026-01-01T00:00:00Z",
        "updated_at": "2026-01-01T00:00:00Z",
        "tasks": [
            {
                "id": "task-1",
                "title": "Test task",
                "description": "A test task",
                "phase": 1,
                "status": "pending",
                "depends_on": [],
                "acceptance_criteria": ["File exists", "Tests pass"],
                "assigned_agent": "Booster-subagent",
                "attempt_count": 0,
                "verification_result": None,
                "user_guidance": None,
                "failure_log": [],
                "history": [],
            }
        ],
    }


def test_write_and_read_roundtrip(tmp_path):
    manifest = _sample_manifest()
    path = str(tmp_path / "manifest.json")
    write_manifest(path, manifest)
    result = read_manifest(path)
    assert result["mission"] == "Test Mission"
    assert len(result["tasks"]) == 1


def test_atomic_write_updates_updated_at(tmp_path):
    manifest = _sample_manifest()
    path = str(tmp_path / "manifest.json")
    write_manifest(path, manifest)
    result = read_manifest(path)
    # updated_at should be freshly set
    assert result["updated_at"] != "2026-01-01T00:00:00Z"


def test_find_task_found(tmp_path):
    manifest = _sample_manifest()
    task = find_task(manifest, "task-1")
    assert task is not None
    assert task["id"] == "task-1"


def test_find_task_not_found(tmp_path):
    manifest = _sample_manifest()
    task = find_task(manifest, "task-999")
    assert task is None


def test_update_task(tmp_path):
    manifest = _sample_manifest()
    updated = update_task(manifest, "task-1", {"status": "in-progress"})
    assert updated["status"] == "in-progress"
    # In-place update
    assert find_task(manifest, "task-1")["status"] == "in-progress"


def test_update_task_not_found():
    manifest = _sample_manifest()
    with pytest.raises(KeyError):
        update_task(manifest, "task-999", {"status": "done"})


def test_file_not_found_raises():
    with pytest.raises(FileNotFoundError):
        read_manifest("/nonexistent/path/manifest.json")


def test_atomic_write_no_tmp_left(tmp_path):
    """No .tmp files should remain after write."""
    manifest = _sample_manifest()
    path = str(tmp_path / "manifest.json")
    write_manifest(path, manifest)
    tmp_files = [f for f in os.listdir(tmp_path) if f.endswith(".tmp")]
    assert tmp_files == []
