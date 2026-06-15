"""Append-only JSONL mission log."""

import json
import os
from datetime import datetime, timezone
from typing import Iterator, Optional

KNOWN_EVENTS = {
    "mission_started",
    "mission_resumed",
    "mission_completed",
    "task_started",
    "task_completed",
    "task_failed",
    "task_scrubbed",
    "step_entered",
    "step_completed",
    "verification_recorded",
    "user_input_requested",
    "user_input_received",
}


def _now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def append_event(log_path: str, event_type: str, task_id: Optional[str] = None, data: Optional[dict] = None) -> dict:
    """Append a single JSON event line to the log file. Returns the event dict."""
    event = {"event": event_type, "ts": _now_iso()}
    if task_id:
        event["task_id"] = task_id
    if data:
        event.update(data)

    os.makedirs(os.path.dirname(os.path.abspath(log_path)), exist_ok=True)
    with open(log_path, "a", encoding="utf-8") as f:
        f.write(json.dumps(event) + "\n")
    return event


def read_log(log_path: str) -> list:
    """Read all valid log events. Discards any malformed final line (crash-safe)."""
    if not os.path.exists(log_path):
        return []
    events = []
    with open(log_path, "r", encoding="utf-8") as f:
        lines = f.readlines()
    for i, line in enumerate(lines):
        line = line.strip()
        if not line:
            continue
        try:
            events.append(json.loads(line))
        except json.JSONDecodeError:
            # Discard malformed line — if it's the last line, it's a crash artifact
            if i < len(lines) - 1:
                # Mid-file corruption — re-raise
                raise
    return events
