# MissionCtrl v2 — Honest Assessment

*Written 2026-03-18. Assesses the state of the codebase immediately after the v2 implementation.*

---

## Overall Verdict

**v2 is a meaningful improvement over v1.** The core goal — replacing fragile LLM-based JSON editing and state validation with a deterministic Python CLI — is achieved. The state machine is enforced, manifest writes are atomic, crash recovery is programmatic, and 29 unit tests prove the core modules work. Houston went from ~500 lines to ~170.

That said, several real weaknesses remain. Some are correctness issues. Others are architectural seams that will cause friction at scale. None are showstoppers for a single developer using this today, but they compound in team settings or on larger missions.

---

## What Works Well

### 1. Atomic manifest writes
`write_manifest()` uses `tempfile.mkstemp()` + `os.replace()` — the only safe way to update a single JSON file from multiple potential writers. No half-written manifests possible.

### 2. Crash-safe JSONL log
`read_log()` discards only the last line on parse failure. This correctly handles the crash case (truncated final write) without discarding good prior entries. The tests confirm this.

### 3. State machine is clean and correct
`VALID_TRANSITIONS` is a plain dict — easy to audit, easy to test. Terminal states are handled explicitly. Exit code 3 for invalid transitions is the right design (distinguishable from validation errors).

### 4. Houston is actually usable now
170 lines vs 500. The inline templates, event catalog, and escalation dialog box were dead weight. Referencing them via `cat docs/templates/debrief.md` is the right call — they're static content, not agent logic.

### 5. Criteria cookbook fills a real gap
The 30+ concrete examples with an explicit anti-patterns box address the root cause of bad acceptance criteria. This is the most user-facing improvement in the whole release.

### 6. Test coverage on the right things
The 29 tests cover state machine transitions, CRUD + corruption safety for manifests, all recovery scenarios, and plan parsing edge cases. These are the modules that were broken in v1.

---

## Weaknesses

### Critical

#### W1 — The `transition` command pollutes the event log
Every `missionctrl transition` call appends a `step_completed` event to `mission-log.jsonl` unconditionally:

```python
append_event(log_path, "step_completed", task_id=args.task_id, data=log_data)
```

This is wrong. `step_completed` has semantic meaning: "a subagent finished work." A bare state transition (pending → in-progress) is not a step completion. Houston also logs `step_completed` manually. The result is every transition firing two log entries — one real, one spurious — and `missionctrl recover` reading corrupted state from the noise.

**Impact:** Recovery logic becomes unreliable on a real mission. The `interrupted_step` detection reads all `step_completed` events; spurious ones from transitions mask genuinely interrupted steps.

#### W2 — No manifest locking under parallel execution
The parallel execution flow (`missionctrl levels` → 3 simultaneous tasks) has a TOCTOU race:

```
Task A: read_manifest() → modify task-1 → write_manifest()
Task B: read_manifest() → modify task-2 → write_manifest()  ← clobbers task-1's update
```

`os.replace()` is atomic but it replaces the *whole file*. If two Houston subagents both read the manifest, update different tasks, and write back, the second write loses the first's changes. This is not a hypothetical — v2 explicitly enables parallel task execution.

**Impact:** Silent data loss in parallel missions. Attempt counts, failure logs, and history entries disappear.

#### W3 — `setup.py` packaging is broken for non-editable installs
`setup.py` has `py_modules=["missionctrl"]` (the entrypoint) and `find_packages()` (which finds `lib`). The entry point function runs:

```python
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "lib"))
from lib.state_machine import ...
```

For an editable install (`pip install -e .`) this works because `cli/` stays on sys.path. For a real install (`pip install .`), `__file__` points into the site-packages directory and `lib` would be installed as a top-level package named `lib` — which will collide with any other package named `lib`. The `sys.path` manipulation is a symptom of the wrong package structure; the right fix is to use a proper package namespace (`missionctrl_lib` or nest under `missionctrl/`).

**Impact:** `pip install missionctrl` (non-editable) may silently fail or import the wrong `lib`.

---

### High

#### W4 — `plan_parser.py` is fragile against LLM variance
The parser assumes the FlightPlan agent outputs *exactly* the format it was instructed to use. In practice, LLMs drift:

- "**Depends on:** Phase 1, Phase 2" vs "**Depends on:** Phase 1 and Phase 2" vs "**Depends on:** task-1"
- "**Target files:** `src/foo.py`" (backtick-wrapped) vs plain text
- Phase headers like "### Phase 1: CLI (Backend)" — the `:` after the parenthetical gets included in the title
- Multi-line objectives: `**Objective:** \n<text>` (LLMs sometimes add a newline)

The `_parse_depends_on()` function handles some variants but not all. There is no error reported when a criterion is parsed as empty (e.g., `- [ ]` with no text following).

Additionally, the frontend/backend agent heuristic (checking if the phase *title* contains "ui", "style", etc.) is too coarse. "Optimize database query styles" assigns to Payload.

**Impact:** Silent misparses produce bad manifests. Users notice only when a task fails.

#### W5 — Recovery is diagnostic only, never fixes
`missionctrl recover` reports inconsistencies but never acts on them:

```
⚠ Task task-2: log says completed but manifest says 'in-progress'
```

The user then has to manually run `missionctrl transition task-2 done` to reconcile. In a crash-recovery scenario the user is under stress and may not know which transitions to run. The whole point of a recovery command is to fix the state automatically.

**Impact:** The crash-recovery story works in the happy path (no inconsistencies) but fails for the harder cases where the log and manifest actually diverged.

#### W6 — `split` creates sub-tasks with placeholder acceptance criteria
When a task is split via `missionctrl split`, both sub-tasks receive:

```json
"acceptance_criteria": [
  "[MANUAL] Sub-task acceptance criteria to be defined",
  "[MANUAL] Implementation meets original task intent"
]
```

This means every split task will always be marked GO by FlightCheck (MANUAL criteria never cause NO-GO). A critical enforcement gate is silently disabled until the user remembers to edit the manifest by hand.

**Impact:** Tasks can ship without any real verification after a split.

---

### Medium

#### W7 — No `--json` output flag
All commands print human-readable text. Houston and other agents running CLI commands need machine-readable output to extract task IDs, statuses, and levels. Right now the only option is string parsing — brittle and locale-sensitive.

Example pain point: `missionctrl levels` produces a formatted table. Houston has to parse "Level 0 (run in parallel...)" to extract task IDs.

#### W8 — `missionctrl log --data` requires shell-escaped JSON
```bash
missionctrl log step_entered --task-id task-1 --data '{"step":"boost","agent":"Booster-subagent"}'
```
Single-quoting JSON works in bash but fails in Windows cmd.exe and PowerShell. Given the repo targets Windows (the dev machine), this is a practical friction point. The data fields should be individual flags (`--step boost --agent Booster-subagent`).

#### W9 — `missionctrl levels` silently handles cycles with level 0
The topological sort has a cycle guard that returns 0 for any task in a detected cycle:

```python
if tid in visited:
    return 0  # cycle guard
```

This puts all tasks in a cycle at Level 0 (parallel), which is the opposite of safe — cyclic tasks will all try to start simultaneously, potentially running tasks before their dependencies. A cycle should be an error with exit code 1.

#### W10 — `expected-manifest.json` in scenario 01 can't be diffed programmatically
The file has hardcoded timestamps (`"2026-01-01T00:00:00Z"`) and `plan_source` as a relative path. `missionctrl init` produces real timestamps and the actual relative path. There is no test that actually diffs the output against the expected file. The file is documentation, not a test fixture.

#### W11 — `schemas/manifest-schema.json` description references deleted agents
```json
"description": "Schema for manifest.json — the mission tracking artifact. Generated by Manifest-subagent, updated by Telemetry-subagent..."
```
Both agents were deleted in v2. Minor but misleading.

---

### Low

#### W12 — Unknown log event types warn but don't error by default
`missionctrl log unknown_event` prints a warning to stderr and proceeds. This lets typos go unnoticed. Should be opt-in (`--allow-unknown-events`) to pass through unknowns, with error as default.

#### W13 — `transition` does not re-validate manifest schema after update
After updating task state, the manifest is written without re-running `jsonschema.validate`. A Houston bug that sets `attempt_count` to a string would be silently persisted.

#### W14 — No changelog or migration guide from v1
Users with existing v1 missions (no `mission-log.jsonl`, no `missionctrl` installed) have no documented migration path. `missionctrl init` on a pre-existing plan works, but Houston's updated workflow references `missionctrl recover` before the tool is installed.

---

## Test Coverage Gaps

| Area | Current coverage | Gap |
|------|-----------------|-----|
| State machine | Comprehensive | None |
| Manifest CRUD | Comprehensive | None |
| Plan parser | 9 tests, good basic cases | Doesn't test malformed/variant LLM output |
| Recovery | 5 tests, good scenario coverage | Doesn't test log+manifest divergence reconciliation |
| CLI commands | None (only unit tests) | `init`, `split`, `levels`, `validate`, `status` untested end-to-end |
| Parallel safety | None | No concurrent write test |
| `test-transitions.sh` | Good happy-path coverage | Doesn't test `split`, `log`, or compound workflows |

---

## Scoring

| Dimension | v1 | v2 |
|-----------|----|----|
| State machine enforcement | ❌ Prompt-based | ✅ CLI, exit codes |
| Manifest write safety | ❌ LLM edits JSON | ✅ Atomic temp+rename |
| Crash recovery | ⚠️ Houston interprets log | ✅ Programmatic `recover` |
| Parallel safety | N/A | ❌ TOCTOU race |
| Test coverage | ❌ Zero | ✅ 29 unit tests |
| Packaging | N/A | ⚠️ Editable-only reliable |
| Houston prompt size | ❌ ~500 lines | ✅ ~170 lines |
| Acceptance criteria guidance | ⚠️ Rules only | ✅ Cookbook with 30+ examples |
| Plan parsing | ❌ LLM rewrites JSON | ⚠️ Regex (fragile) |
| Platform adapters | ⚠️ Aspirational | ✅ 4 adapters exist |
| Machine-readable output | N/A | ❌ Human text only |
