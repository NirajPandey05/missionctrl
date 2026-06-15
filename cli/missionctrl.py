#!/usr/bin/env python3
"""MissionCtrl CLI — deterministic enforcement layer for multi-agent orchestration."""

import argparse
import json
import os
import sys
from datetime import datetime, timezone

# Adjust path so lib/ is importable when run as a script
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "lib"))

from lib.state_machine import (
    validate, InvalidTransitionError, VALID_TRANSITIONS, ALL_STATUSES,
    check_done_guard,
)
from lib.manifest import read_manifest, write_manifest, find_task, update_task
from lib.log import append_event, read_log, KNOWN_EVENTS
from lib.recovery import recover
from lib.plan_parser import parse_plan, extract_mission_title

# Exit codes
EXIT_OK = 0
EXIT_VALIDATION_ERROR = 1
EXIT_FILE_NOT_FOUND = 2
EXIT_INVALID_TRANSITION = 3


def _now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _default_manifest_path(manifest_arg: str = None) -> str:
    return manifest_arg or "manifest.json"


def _default_log_path(log_arg: str = None, manifest_path: str = None) -> str:
    if log_arg:
        return log_arg
    if manifest_path:
        return os.path.join(os.path.dirname(os.path.abspath(manifest_path)), "mission-log.jsonl")
    return "mission-log.jsonl"


# ── Commands ──────────────────────────────────────────────────────────────────

def cmd_init(args) -> int:
    """Parse plan.md → manifest.json, print task table."""
    plan_path = args.plan
    if not os.path.exists(plan_path):
        print(f"error: plan file not found: {plan_path}", file=sys.stderr)
        return EXIT_FILE_NOT_FOUND

    with open(plan_path, "r", encoding="utf-8") as f:
        md_text = f.read()

    tasks = parse_plan(md_text, plan_source=plan_path)
    if not tasks:
        print("error: no phases found in plan.md — check format", file=sys.stderr)
        return EXIT_VALIDATION_ERROR

    mission_title = extract_mission_title(md_text)
    now = _now_iso()

    manifest = {
        "mission": mission_title,
        "plan_source": os.path.relpath(plan_path),
        "created_at": now,
        "updated_at": now,
        "tasks": tasks,
    }

    # Validate against schema if jsonschema available
    schema_path = os.path.join(os.path.dirname(__file__), "..", "schemas", "manifest-schema.json")
    if os.path.exists(schema_path):
        try:
            import jsonschema
            with open(schema_path, "r", encoding="utf-8") as f:
                schema = json.load(f)
            jsonschema.validate(manifest, schema)
        except ImportError:
            pass
        except jsonschema.ValidationError as e:
            print(f"error: generated manifest fails schema validation: {e.message}", file=sys.stderr)
            return EXIT_VALIDATION_ERROR

    out_dir = args.output_dir or os.path.dirname(os.path.abspath(plan_path))
    os.makedirs(out_dir, exist_ok=True)
    out_path = os.path.join(out_dir, "manifest.json")
    write_manifest(out_path, manifest)

    # Print task table
    print(f"Mission: {mission_title}")
    print(f"Tasks:   {len(tasks)}")
    print(f"Output:  {out_path}")
    print()
    print(f"{'ID':<12} {'Phase':<6} {'Agent':<20} {'Title'}")
    print("-" * 72)
    for t in tasks:
        print(f"{t['id']:<12} {t['phase']:<6} {t['assigned_agent']:<20} {t['title']}")
    return EXIT_OK


def cmd_status(args) -> int:
    """Show task counts, current/next task, last log event."""
    manifest_path = _default_manifest_path(args.manifest)
    if not os.path.exists(manifest_path):
        print(f"error: manifest not found: {manifest_path}", file=sys.stderr)
        return EXIT_FILE_NOT_FOUND

    manifest = read_manifest(manifest_path)
    tasks = manifest.get("tasks", [])

    counts = {}
    for t in tasks:
        s = t["status"]
        counts[s] = counts.get(s, 0) + 1

    current = next((t for t in tasks if t["status"] in ("in-progress", "review", "verification")), None)
    next_task = next((t for t in tasks if t["status"] == "pending"), None)

    print(f"Mission: {manifest.get('mission', '—')}")
    print(f"Updated: {manifest.get('updated_at', '—')}")
    print()
    print("Status breakdown:")
    for status in ("pending", "in-progress", "review", "verification", "done", "failed", "awaiting-user-input", "scrubbed"):
        n = counts.get(status, 0)
        if n:
            print(f"  {status:<22} {n}")
    print()
    if current:
        print(f"Current task: {current['id']} — {current['title']} [{current['status']}]")
    if next_task:
        print(f"Next task:    {next_task['id']} — {next_task['title']}")

    # Last log event
    log_path = _default_log_path(None, manifest_path)
    events = read_log(log_path)
    if events:
        last = events[-1]
        print(f"\nLast log event: {last.get('event')} @ {last.get('ts')}", end="")
        if "task_id" in last:
            print(f" (task: {last['task_id']})", end="")
        print()

    return EXIT_OK


def cmd_transition(args) -> int:
    """Validated state transition, atomic manifest update."""
    manifest_path = _default_manifest_path(args.manifest)
    if not os.path.exists(manifest_path):
        print(f"error: manifest not found: {manifest_path}", file=sys.stderr)
        return EXIT_FILE_NOT_FOUND

    manifest = read_manifest(manifest_path)
    task = find_task(manifest, args.task_id)
    if task is None:
        print(f"error: task '{args.task_id}' not found", file=sys.stderr)
        return EXIT_VALIDATION_ERROR

    from_status = task["status"]
    to_status = args.new_status

    try:
        validate(from_status, to_status)
        # Content gate: 'done' requires a recorded FlightCheck GO for this cycle.
        if to_status == "done":
            check_done_guard(task)
    except InvalidTransitionError as e:
        print(f"error: {e}", file=sys.stderr)
        return EXIT_INVALID_TRANSITION

    now = _now_iso()
    agent = args.agent or "cli"

    # Build updates
    updates = {"status": to_status}

    # Entering implementation starts a fresh verification cycle — clear any prior
    # GO/NO-GO so a stale result can't satisfy the done guard on a retry.
    if to_status == "in-progress":
        updates["verification_result"] = None

    # Append to history
    history_entry = {
        "timestamp": now,
        "from_status": from_status,
        "to_status": to_status,
        "agent": agent,
    }
    task.setdefault("history", []).append(history_entry)

    # Handle failure transitions
    if to_status == "failed":
        task["attempt_count"] = task.get("attempt_count", 0) + 1
        if args.failure_details:
            failure_entry = {
                "attempt": task["attempt_count"],
                "timestamp": now,
                "summary": args.failure_details,
            }
            task.setdefault("failure_log", []).append(failure_entry)

    # Handle awaiting-user-input
    if to_status == "in-progress" and from_status == "awaiting-user-input":
        if args.user_guidance:
            updates["user_guidance"] = args.user_guidance
        updates["attempt_count"] = 0

    updates["status"] = to_status
    task.update(updates)

    write_manifest(manifest_path, manifest)

    # Also append to log
    log_path = _default_log_path(None, manifest_path)
    log_data = {"from_status": from_status, "to_status": to_status, "agent": agent}
    if args.failure_details:
        log_data["failure_details"] = args.failure_details
    append_event(log_path, "step_completed", task_id=args.task_id, data=log_data)

    print(f"ok: {args.task_id} {from_status} -> {to_status}")
    return EXIT_OK


def cmd_verify(args) -> int:
    """Record a FlightCheck GO/NO-GO artifact on a task (gates the 'done' transition)."""
    manifest_path = _default_manifest_path(args.manifest)
    if not os.path.exists(manifest_path):
        print(f"error: manifest not found: {manifest_path}", file=sys.stderr)
        return EXIT_FILE_NOT_FOUND

    manifest = read_manifest(manifest_path)
    task = find_task(manifest, args.task_id)
    if task is None:
        print(f"error: task '{args.task_id}' not found", file=sys.stderr)
        return EXIT_VALIDATION_ERROR

    result = args.result.strip().upper().replace("_", "-")
    if result not in ("GO", "NO-GO"):
        print(f"error: --result must be GO or NO-GO (got '{args.result}')", file=sys.stderr)
        return EXIT_VALIDATION_ERROR

    # A result can only be recorded while the task is actually under verification.
    if task["status"] != "verification":
        print(
            f"error: cannot record verification result while task '{args.task_id}' is "
            f"'{task['status']}' — it must be in 'verification'",
            file=sys.stderr,
        )
        return EXIT_VALIDATION_ERROR

    now = _now_iso()
    agent = args.agent or "FlightCheck-subagent"
    artifact = {
        "result": result,
        "agent": agent,
        "timestamp": now,
        "attempt": task.get("attempt_count", 0),
    }
    if args.evidence:
        artifact["evidence"] = args.evidence
    task["verification_result"] = artifact

    write_manifest(manifest_path, manifest)

    log_path = _default_log_path(None, manifest_path)
    append_event(log_path, "verification_recorded", task_id=args.task_id,
                 data={"result": result, "agent": agent})

    print(f"recorded: {args.task_id} verification {result} (by {agent})")
    return EXIT_OK


def cmd_log(args) -> int:
    """Append an event to mission-log.jsonl."""
    manifest_path = _default_manifest_path(args.manifest)
    log_path = _default_log_path(None, manifest_path)

    if args.event_type not in KNOWN_EVENTS:
        print(f"warning: unknown event type '{args.event_type}'. Known: {sorted(KNOWN_EVENTS)}", file=sys.stderr)

    data = {}
    if args.data:
        try:
            data = json.loads(args.data)
        except json.JSONDecodeError as e:
            print(f"error: --data must be valid JSON: {e}", file=sys.stderr)
            return EXIT_VALIDATION_ERROR

    event = append_event(log_path, args.event_type, task_id=args.task_id, data=data)
    print(f"logged: {json.dumps(event)}")
    return EXIT_OK


def cmd_recover(args) -> int:
    """Reconstruct mission state from log + manifest cross-reference."""
    manifest_path = _default_manifest_path(args.manifest)
    log_path = _default_log_path(args.log, manifest_path)

    state = recover(manifest_path, log_path)

    print("Recovery state:")
    print(f"  Completed tasks:   {state['completed_tasks'] or '(none)'}")
    print(f"  In-progress task:  {state['in_progress_task'] or '(none)'}")
    print(f"  Awaiting input:    {state['awaiting_input_task'] or '(none)'}")
    if state["interrupted_step"]:
        s = state["interrupted_step"]
        print(f"  Interrupted step:  {s['step']} on {s['task_id']}")
    else:
        print(f"  Interrupted step:  (none)")

    if state["inconsistencies"]:
        print("\nInconsistencies:")
        for msg in state["inconsistencies"]:
            print(f"  ! {msg}")
    else:
        print("\nNo inconsistencies detected.")

    return EXIT_OK


def cmd_validate(args) -> int:
    """Schema validation via jsonschema + custom checks."""
    manifest_path = _default_manifest_path(args.manifest)
    if not os.path.exists(manifest_path):
        print(f"error: manifest not found: {manifest_path}", file=sys.stderr)
        return EXIT_FILE_NOT_FOUND

    try:
        manifest = read_manifest(manifest_path)
    except json.JSONDecodeError as e:
        print(f"error: manifest is not valid JSON: {e}", file=sys.stderr)
        return EXIT_VALIDATION_ERROR

    # Schema validation
    schema_path = os.path.join(os.path.dirname(__file__), "..", "schemas", "manifest-schema.json")
    if os.path.exists(schema_path):
        try:
            import jsonschema
            with open(schema_path, "r", encoding="utf-8") as f:
                schema = json.load(f)
            jsonschema.validate(manifest, schema)
            print("Schema validation: PASS")
        except ImportError:
            print("Schema validation: SKIPPED (jsonschema not installed)")
        except jsonschema.ValidationError as e:
            print(f"Schema validation: FAIL — {e.message}", file=sys.stderr)
            return EXIT_VALIDATION_ERROR
    else:
        print("Schema validation: SKIPPED (schema file not found)")

    # Custom checks
    errors = []
    tasks = manifest.get("tasks", [])
    ids = [t["id"] for t in tasks]

    for task in tasks:
        tid = task["id"]
        # Check depends_on references exist
        for dep in task.get("depends_on", []):
            if dep not in ids:
                errors.append(f"Task {tid}: depends_on '{dep}' not found")
        # Check acceptance criteria count
        if len(task.get("acceptance_criteria", [])) < 2:
            errors.append(f"Task {tid}: fewer than 2 acceptance criteria")

    if errors:
        print("Custom checks: FAIL")
        for e in errors:
            print(f"  - {e}", file=sys.stderr)
        return EXIT_VALIDATION_ERROR

    print("Custom checks: PASS")
    print(f"ok: manifest valid ({len(tasks)} tasks)")
    return EXIT_OK


def cmd_split(args) -> int:
    """Scrub original task, create task-Na and task-Nb sub-tasks."""
    manifest_path = _default_manifest_path(args.manifest)
    if not os.path.exists(manifest_path):
        print(f"error: manifest not found: {manifest_path}", file=sys.stderr)
        return EXIT_FILE_NOT_FOUND

    manifest = read_manifest(manifest_path)
    original = find_task(manifest, args.task_id)
    if original is None:
        print(f"error: task '{args.task_id}' not found", file=sys.stderr)
        return EXIT_VALIDATION_ERROR

    try:
        sub_titles = json.loads(args.into)
        if not isinstance(sub_titles, list) or len(sub_titles) < 2:
            raise ValueError("must be a JSON array with >=2 items")
    except (json.JSONDecodeError, ValueError) as e:
        print(f"error: --into must be a JSON array of strings: {e}", file=sys.stderr)
        return EXIT_VALIDATION_ERROR

    now = _now_iso()
    # Scrub original
    original["status"] = "scrubbed"
    original.setdefault("history", []).append({
        "timestamp": now, "from_status": original["status"],
        "to_status": "scrubbed", "agent": "cli:split"
    })

    # Insert new sub-tasks after original
    original_idx = next(i for i, t in enumerate(manifest["tasks"]) if t["id"] == args.task_id)
    sub_tasks = []
    for i, title in enumerate(sub_titles):
        suffix = chr(ord("a") + i)
        sub_task = {
            "id": f"{args.task_id}{suffix}",
            "title": title,
            "description": f"Sub-task of {args.task_id}: {title}",
            "phase": original.get("phase", 1),
            "status": "pending",
            "depends_on": [f"{args.task_id}{chr(ord('a') + j)}" for j in range(i)] or original.get("depends_on", []),
            "acceptance_criteria": ["[MANUAL] Sub-task acceptance criteria to be defined", "[MANUAL] Implementation meets original task intent"],
            "assigned_agent": original.get("assigned_agent", "Booster-subagent"),
            "attempt_count": 0,
            "verification_result": None,
            "user_guidance": None,
            "failure_log": [],
            "history": [{
                "timestamp": now, "from_status": None,
                "to_status": "pending", "agent": "cli:split"
            }],
        }
        sub_tasks.append(sub_task)

    # Insert sub-tasks after original
    manifest["tasks"][original_idx + 1:original_idx + 1] = sub_tasks
    write_manifest(manifest_path, manifest)

    print(f"Split {args.task_id} -> {[t['id'] for t in sub_tasks]}")
    for t in sub_tasks:
        print(f"  {t['id']}: {t['title']}")
    return EXIT_OK


def cmd_levels(args) -> int:
    """Compute dependency levels for parallel execution."""
    manifest_path = _default_manifest_path(args.manifest)
    if not os.path.exists(manifest_path):
        print(f"error: manifest not found: {manifest_path}", file=sys.stderr)
        return EXIT_FILE_NOT_FOUND

    manifest = read_manifest(manifest_path)
    tasks = manifest.get("tasks", [])

    # Only consider non-done, non-scrubbed tasks
    active = [t for t in tasks if t["status"] not in ("done", "scrubbed")]

    # Topological level assignment
    task_map = {t["id"]: t for t in active}
    levels = {}
    visited = set()

    def assign_level(tid: str) -> int:
        if tid in levels:
            return levels[tid]
        if tid in visited:
            return 0  # cycle guard
        visited.add(tid)
        task = task_map.get(tid)
        if not task:
            return 0
        deps = [d for d in task.get("depends_on", []) if d in task_map]
        if not deps:
            levels[tid] = 0
        else:
            levels[tid] = max(assign_level(d) for d in deps) + 1
        return levels[tid]

    for t in active:
        assign_level(t["id"])

    # Group by level
    max_level = max(levels.values(), default=-1)
    print(f"Dependency levels for {len(active)} active tasks:")
    print()
    for lvl in range(max_level + 1):
        group = [t for t in active if levels.get(t["id"]) == lvl]
        print(f"  Level {lvl} (run in parallel, up to 3):")
        for t in group:
            print(f"    {t['id']:<12} [{t['status']:<22}] {t['title']}")
        print()

    return EXIT_OK


# ── Argument Parser ───────────────────────────────────────────────────────────

def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="missionctrl",
        description="MissionCtrl v2 — deterministic enforcement layer for multi-agent orchestration",
    )
    sub = p.add_subparsers(dest="command", metavar="<command>")

    # init
    init_p = sub.add_parser("init", help="Parse plan.md -> manifest.json")
    init_p.add_argument("plan", help="Path to plan.md")
    init_p.add_argument("--output-dir", dest="output_dir", help="Output directory (default: plan file's directory)")

    # status
    status_p = sub.add_parser("status", help="Show mission status")
    status_p.add_argument("--manifest", help="Path to manifest.json (default: manifest.json)")

    # transition
    trans_p = sub.add_parser("transition", help="Transition a task to a new status")
    trans_p.add_argument("task_id", help="Task ID (e.g. task-1)")
    trans_p.add_argument("new_status", help="New status")
    trans_p.add_argument("--manifest", help="Path to manifest.json")
    trans_p.add_argument("--failure-details", dest="failure_details", help="Failure description (for 'failed' transitions)")
    trans_p.add_argument("--user-guidance", dest="user_guidance", help="User guidance (for awaiting-user-input -> in-progress)")
    trans_p.add_argument("--agent", help="Agent name performing the transition (default: cli)")

    # verify
    verify_p = sub.add_parser("verify", help="Record a FlightCheck GO/NO-GO result (gates 'done')")
    verify_p.add_argument("task_id", help="Task ID (e.g. task-1)")
    verify_p.add_argument("--result", required=True, help="GO or NO-GO")
    verify_p.add_argument("--evidence", help="Short evidence summary from FlightCheck")
    verify_p.add_argument("--agent", help="Verifying agent (default: FlightCheck-subagent)")
    verify_p.add_argument("--manifest", help="Path to manifest.json")

    # log
    log_p = sub.add_parser("log", help="Append an event to mission-log.jsonl")
    log_p.add_argument("event_type", help="Event type (e.g. task_started)")
    log_p.add_argument("--task-id", dest="task_id", help="Task ID")
    log_p.add_argument("--data", help="Additional JSON data")
    log_p.add_argument("--manifest", help="Path to manifest.json (used to locate log file)")

    # recover
    rec_p = sub.add_parser("recover", help="Reconstruct mission state from log + manifest")
    rec_p.add_argument("--manifest", help="Path to manifest.json")
    rec_p.add_argument("--log", help="Path to mission-log.jsonl")

    # validate
    val_p = sub.add_parser("validate", help="Validate manifest against schema")
    val_p.add_argument("--manifest", help="Path to manifest.json")

    # split
    split_p = sub.add_parser("split", help="Split a task into sub-tasks")
    split_p.add_argument("task_id", help="Task ID to split")
    split_p.add_argument("--into", required=True, help='JSON array of sub-task titles, e.g. \'["Sub 1", "Sub 2"]\'')
    split_p.add_argument("--manifest", help="Path to manifest.json")

    # levels
    levels_p = sub.add_parser("levels", help="Show dependency levels for parallel execution")
    levels_p.add_argument("--manifest", help="Path to manifest.json")

    return p


def main():
    parser = build_parser()
    args = parser.parse_args()

    if not args.command:
        parser.print_help()
        sys.exit(EXIT_OK)

    dispatch = {
        "init": cmd_init,
        "status": cmd_status,
        "transition": cmd_transition,
        "verify": cmd_verify,
        "log": cmd_log,
        "recover": cmd_recover,
        "validate": cmd_validate,
        "split": cmd_split,
        "levels": cmd_levels,
    }

    handler = dispatch.get(args.command)
    if handler is None:
        print(f"error: unknown command '{args.command}'", file=sys.stderr)
        sys.exit(EXIT_VALIDATION_ERROR)

    sys.exit(handler(args))


if __name__ == "__main__":
    main()
