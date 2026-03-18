# MissionCtrl v3 — Improvements Specification

*Written 2026-03-18. Builds directly on the v2 assessment.*

---

## Design Philosophy

v1 problem: everything was prompt-based — unreliable.
v2 solution: deterministic CLI enforcement layer — correct but incomplete.
v3 goal: **close the seams** — fix the real correctness gaps, make the CLI usable as infrastructure (not just a helper script), and prove the system works end-to-end without a human babysitting every step.

**Implementation order: C1 → C2 → C3 → H4 → H5 → H6 → M7**
(Critical fixes first, high-value improvements second, major features last.)

---

## Critical Fixes (must ship)

### C1 — Fix log pollution from `transition`

**Problem (W1):** Every `missionctrl transition` call emits a `step_completed` event, creating duplicate events that corrupt `missionctrl recover` output.

**Fix:** Remove the `append_event` call from `cmd_transition`. State transitions are not step completions. The log is Houston's responsibility to write at the right semantic moments.

```python
# REMOVE from cmd_transition():
append_event(log_path, "step_completed", task_id=args.task_id, data=log_data)
```

Instead, add a `--log-event` flag to `transition` as an opt-in:

```bash
missionctrl transition task-1 in-progress --log-event task_started
```

This keeps the CLI composable without forcing log noise on every call.

**Test additions:**
- `transition` without `--log-event` produces zero log entries
- `transition` with `--log-event task_started` produces exactly one log entry of that type

---

### C2 — Fix packaging for non-editable installs

**Problem (W3):** The current package structure conflates the entry point script (`missionctrl.py`) with the library (`lib/`), creating a `sys.path` hack that only works for editable installs.

**New structure:**

```
cli/
├── missionctrl/              # Top-level package (was flat lib/ + missionctrl.py)
│   ├── __init__.py
│   ├── __main__.py           # Entry point: from .cli import main; main()
│   ├── cli.py                # argparse dispatch (was missionctrl.py)
│   ├── state_machine.py
│   ├── manifest.py
│   ├── log.py
│   ├── recovery.py
│   └── plan_parser.py
├── setup.py                  # entry_points: missionctrl=missionctrl:main
├── requirements.txt
└── tests/
    └── ...                   # from missionctrl.state_machine import ...
```

**setup.py change:**

```python
setup(
    name="missionctrl",
    packages=["missionctrl"],
    entry_points={"console_scripts": ["missionctrl=missionctrl.cli:main"]},
    ...
)
```

This is the standard Python packaging pattern. No `sys.path` hacks, works for both `pip install -e .` and `pip install .`.

---

### C3 — Add manifest file locking for parallel writes

**Problem (W2):** Two parallel tasks updating different fields of `manifest.json` simultaneously will have the second write clobber the first. `os.replace()` is atomic but replaces the whole file.

**Fix:** Use Python's `fcntl.flock()` (Unix) / `msvcrt.locking()` (Windows) to acquire an exclusive lock before read-modify-write:

```python
# manifest.py addition
import contextlib

@contextlib.contextmanager
def _locked(path: str):
    """Acquire an exclusive file lock for the duration of a manifest update."""
    lock_path = path + ".lock"
    with open(lock_path, "w") as f:
        try:
            if sys.platform == "win32":
                import msvcrt
                msvcrt.locking(f.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(f, fcntl.LOCK_EX)
            yield
        finally:
            if sys.platform == "win32":
                import msvcrt
                msvcrt.locking(f.fileno(), msvcrt.LK_UNLCK, 1)
            else:
                import fcntl
                fcntl.flock(f, fcntl.LOCK_UN)
```

Wrap `write_manifest()` with this lock. The lock file (`.lock`) is a separate file so the manifest itself is never locked mid-write.

**Test additions:**
- Two concurrent `missionctrl transition` calls on different tasks do not lose either update
- Lock is released even if write fails (exception safety)

---

## High-Value Improvements

### H4 — Add `--json` output flag to all read commands

**Problem (W7):** Houston and scripts that invoke the CLI cannot reliably parse human-readable output. `missionctrl levels` prints a formatted table; extracting task IDs requires fragile string parsing.

**Add `--json` to:** `status`, `levels`, `validate`, `recover`, `init`

```bash
missionctrl status --json
# → {"mission":"Add Auth","tasks":{"pending":1,"done":3},"current":"task-4","next":"task-5"}

missionctrl levels --json
# → [{"level":0,"tasks":["task-1","task-2"]},{"level":1,"tasks":["task-3"]}]

missionctrl recover --json
# → {"completed_tasks":["task-1"],"in_progress_task":"task-2",...}
```

Update Houston's agent file to use `--json` when extracting data, and reference the JSON field names explicitly in its workflow instructions.

**Test additions:**
- Every `--json` output is valid JSON (parse with `json.loads`, no exceptions)
- Fields match documented schema

---

### H5 — `missionctrl recover --fix`

**Problem (W5):** `missionctrl recover` reports divergence between log and manifest but never fixes it. Users in a post-crash state must manually issue transitions to reconcile.

**Add `--fix` flag:**

```bash
missionctrl recover --fix --manifest manifest.json
# Applies minimal transitions to bring manifest in sync with log truth
# Output: Fixed: task-2 in-progress -> done (log shows task_completed)
#         Fixed: task-3 pending -> in-progress (log shows task_started, no task_completed)
```

**Fix logic:**
- If log has `task_completed` for task X but manifest shows X as `in-progress` → transition X to `done` (bypassing state machine via a `--force` internal flag, since the log is authoritative for recovery)
- If log has `task_started` but no `task_completed` and manifest shows `pending` → transition to `in-progress`
- If log has `user_input_requested` but no `user_input_received` → transition to `awaiting-user-input` if not already

**Test additions:**
- Recovery on scenario 03 (crash fixture) with `--fix` produces consistent manifest
- Dry-run without `--fix` still reports but does not modify

---

### H6 — Replace `split` placeholder criteria with `--criteria` flag

**Problem (W6):** `missionctrl split task-1 --into '["Sub A","Sub B"]'` creates sub-tasks with `[MANUAL]` acceptance criteria. FlightCheck always passes them, making the split gate meaningless.

**New flag:**

```bash
missionctrl split task-1 \
  --into '["Sub A","Sub B"]' \
  --criteria-a '["File X exists","Tests pass"]' \
  --criteria-b '["File Y exists","API returns 200"]'
```

Or, for an interactive workflow, emit a warning and open `manifest.json` in `$EDITOR` after splitting:

```bash
missionctrl split task-1 --into '["A","B"]' --edit
# Opens manifest.json for the user to fill in criteria before continuing
```

**Alternative (simpler):** Add a `missionctrl set-criteria <task-id> '["crit1","crit2"]'` command that updates a task's `acceptance_criteria` in place. This is reusable for option 3 in crew consultation (adjust criteria) which currently requires direct manifest editing.

**Test additions:**
- Split without criteria emits a warning and sets criteria to empty (not MANUAL)
- `validate` fails on a task with fewer than 2 non-MANUAL criteria

---

## Major Features

### M7 — Automated end-to-end integration tests

**Problem:** The 5 integration scenarios in `tests/scenarios/` are manual walkthroughs. There is no automated proof that the full agent loop works.

**Approach:** Build a lightweight mock LLM runner that replays scripted agent responses against the real CLI.

**New directory:**

```
tests/
├── e2e/
│   ├── harness.py              # Mock agent runner: reads script, calls CLI, asserts state
│   ├── scripts/
│   │   ├── happy-path.yaml     # Agent interaction script (see format below)
│   │   ├── retry-scenario.yaml
│   │   └── crash-recovery.yaml
│   └── test_e2e.py             # pytest entry point
```

**Script format (YAML):**

```yaml
mission: "Add Greeting Function"
plan: tests/scenarios/01-happy-path/plan.md

steps:
  - cli: "init {plan} --output-dir {workdir}"
    assert_exit: 0
    assert_manifest:
      tasks[0].status: pending

  - cli: "transition task-1 in-progress"
    assert_exit: 0

  - agent: Booster-subagent
    response: "IMPLEMENTED: greeting.py created, tests passing"

  - cli: "transition task-1 review"
  - agent: QualityGate-subagent
    response: "CLEARED"

  - cli: "transition task-1 verification"
  - agent: FlightCheck-subagent
    response: "GO"
    criteria_results: ["GO", "GO", "GO", "GO"]

  - cli: "transition task-1 done"
    assert_manifest:
      tasks[0].status: done
      tasks[0].attempt_count: 1
```

The `agent:` steps don't call a real LLM — they assert that Houston *would* invoke the agent with the right arguments and inject a scripted response. This tests the full state machine flow, manifest transitions, and log events without needing an LLM subscription.

**Acceptance criteria for M7:**
- `pytest tests/e2e/` runs without network access
- happy-path scenario produces correct final manifest state
- retry-scenario correctly increments `attempt_count`
- crash-recovery scenario correctly identifies resume point via `missionctrl recover`
- CI can run e2e tests in < 30 seconds

---

## Minor Fixes (ship alongside C/H work)

### m1 — `missionctrl levels` should error on circular dependencies

Replace the silent cycle guard with an explicit error:

```
error: circular dependency detected: task-1 → task-2 → task-1
       Use missionctrl validate to see full dependency graph
exit: 1
```

### m2 — Update `schemas/manifest-schema.json` description

Remove references to deleted agents:

```json
"description": "Schema for manifest.json — mission tracking artifact. Generated by missionctrl init, updated by missionctrl transition."
```

### m3 — `missionctrl log` should error on unknown event types by default

```bash
missionctrl log unknown_event  # exits 1 with helpful error
missionctrl log unknown_event --allow-unknown  # proceeds with warning
```

### m4 — `missionctrl transition` should revalidate manifest after write

Add schema validation as a post-write assertion:

```python
if os.path.exists(schema_path):
    jsonschema.validate(manifest, schema)  # after write, not before
```

### m5 — Fix `plan_parser.py` frontend heuristic

Scope the frontend keyword check to the title, not a substring match:

```python
FRONTEND_KEYWORDS = {"ui", "frontend", "component", "view", "page", "style", "css", "react", "vue", "svelte", "angular"}
title_words = set(re.findall(r'\w+', phase_title.lower()))
is_frontend = bool(FRONTEND_KEYWORDS & title_words)
```

This prevents "database query styles" matching `styles`.

### m6 — Make `expected-manifest.json` in scenario 01 actually testable

Replace hardcoded timestamps with a schema-only comparison or add a `--normalize-timestamps` flag to `missionctrl validate` that accepts any valid ISO-8601 datetime:

```bash
missionctrl validate --manifest /tmp/test/manifest.json \
  --expected tests/scenarios/01-happy-path/expected-manifest.json \
  --ignore-fields created_at,updated_at,history
```

---

## Scope Explicitly Out of v3

These are valid future ideas but should not be in v3:

- **Web UI / dashboard** — adds a frontend dependency, out of scope for a CLI tool
- **LLM integration built into CLI** — the CLI is the enforcement layer, not the orchestration layer; Houston stays as a prompt
- **Remote manifest storage (S3, database)** — over-engineered for the current use case; local files work
- **Plugin system** — premature; wait until the core is stable

---

## Files to Create/Modify

| Action | Path |
|--------|------|
| MODIFY | `cli/missionctrl/cli.py` (was `missionctrl.py`) — fix packaging, remove log pollution, add `--json`, `--fix` |
| MODIFY | `cli/missionctrl/manifest.py` — add `_locked()` context manager |
| MODIFY | `cli/missionctrl/log.py` — default-error on unknown events |
| MODIFY | `cli/missionctrl/plan_parser.py` — fix frontend heuristic, tighten regex |
| MODIFY | `cli/missionctrl/state_machine.py` — error on cycles |
| MODIFY | `cli/setup.py` — proper package structure |
| MODIFY | `schemas/manifest-schema.json` — fix description |
| MODIFY | `agents/Houston.agent.md` — reference `--json` flags, update `split` guidance |
| CREATE | `cli/missionctrl/__init__.py`, `__main__.py` |
| CREATE | `cli/tests/test_cli_commands.py` — end-to-end CLI command tests |
| CREATE | `cli/tests/test_parallel_safety.py` — concurrent write tests |
| CREATE | `tests/e2e/harness.py`, `test_e2e.py`, `scripts/*.yaml` |
| MODIFY | `tests/scenarios/01-happy-path/expected-manifest.json` — make testable |

---

## Verification

```bash
# Unit tests (all existing + new)
cd cli && pytest tests/ -v --tb=short
# Target: 50+ tests, 0 failures

# Packaging smoke test (non-editable install)
pip install /c/llmops/missionctrl/cli
missionctrl --help  # must work from any directory

# Parallel safety test
pytest tests/test_parallel_safety.py -v

# End-to-end
pytest tests/e2e/test_e2e.py -v
# Target: 3 scenarios, < 30s, no network

# State machine integration
bash tests/scenarios/05-cli-state-machine/test-transitions.sh missionctrl
# Target: all PASS, exit 0
```
