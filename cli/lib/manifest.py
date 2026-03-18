"""Read/write manifest.json with atomic writes and task CRUD."""

import json
import os
import tempfile
from datetime import datetime, timezone
from typing import Optional


def _now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def read_manifest(path: str) -> dict:
    """Read and parse manifest.json. Raises FileNotFoundError if missing."""
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


def write_manifest(path: str, manifest: dict) -> None:
    """Write manifest.json atomically using a temp file + rename."""
    manifest["updated_at"] = _now_iso()
    dir_ = os.path.dirname(os.path.abspath(path))
    fd, tmp_path = tempfile.mkstemp(dir=dir_, suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(manifest, f, indent=2)
            f.write("\n")
        os.replace(tmp_path, path)
    except Exception:
        try:
            os.unlink(tmp_path)
        except OSError:
            pass
        raise


def find_task(manifest: dict, task_id: str) -> Optional[dict]:
    """Return the task dict matching task_id, or None."""
    for task in manifest.get("tasks", []):
        if task["id"] == task_id:
            return task
    return None


def update_task(manifest: dict, task_id: str, updates: dict) -> dict:
    """Apply updates dict to a task in-place. Returns the updated task.
    Raises KeyError if task not found."""
    task = find_task(manifest, task_id)
    if task is None:
        raise KeyError(f"Task '{task_id}' not found in manifest")
    task.update(updates)
    return task
