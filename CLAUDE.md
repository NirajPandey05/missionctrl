# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## What This Repo Is

**MissionCtrl** is a multi-agent orchestration framework that adds engineering-grade reliability to AI-assisted software development. v2 combines markdown agent definition files (`.agent.md`) with a deterministic Python CLI (`missionctrl`) that enforces state machine transitions, atomic manifest writes, and crash recovery.

Current version: **v2.0** with a verified FlightCheck GO gate for `done` transitions (landed in PR #2). See `v3-improvements-spec.md` for the next planned iteration.

---

## Build System

**Python 3.8+ required. Single external dependency: `jsonschema>=4.0`.**

```bash
# The CLI can be run directly without installation (preferred in this environment):
python cli/missionctrl.py --help

# Or install (note: pip install -e . is broken on this system due to a
# setuptools/setup.py incompatibility — direct invocation above always works):
cd cli && pip install .

# Run unit tests
cd cli && pytest tests/ -v

# Run the benchmark suite
python tests/benchmarks/run.py --cli "python /abs/path/to/cli/missionctrl.py"

# Run the CLI state machine integration test (bash)
bash tests/scenarios/05-cli-state-machine/test-transitions.sh \
  "python /abs/path/to/cli/missionctrl.py"
```

---

## Repository Layout

```
missionctrl/
├── agents/                         # Agent definition files (.agent.md)
│   ├── Houston.agent.md            # Orchestrator — THE DIRECTOR
│   ├── FlightPlan.agent.md         # Navigator — produces plan.md
│   ├── FlightCheck-subagent.agent.md  # Inspector — GO/NO-GO gate
│   ├── Booster-subagent.agent.md   # Backend TDD implementer
│   ├── Payload-subagent.agent.md   # Frontend/UI implementer
│   ├── QualityGate-subagent.agent.md  # Code health reviewer
│   ├── DeepScan-subagent.agent.md  # Deep codebase analyst
│   └── Recon-subagent.agent.md     # Fast codebase scout
├── cli/
│   ├── missionctrl.py              # CLI entry point (all 9 commands)
│   ├── lib/
│   │   ├── state_machine.py        # VALID_TRANSITIONS, validate(), check_done_guard()
│   │   ├── manifest.py             # read/write manifest (atomic via tempfile+rename)
│   │   ├── log.py                  # append_event(), read_log() (JSONL, crash-safe)
│   │   ├── recovery.py             # recover() — cross-references log vs manifest
│   │   └── plan_parser.py          # parse_plan() — FlightPlan markdown → task dicts
│   ├── tests/                      # pytest unit tests (5 files, ~80 tests)
│   ├── setup.py                    # entry_points: missionctrl=missionctrl:main
│   └── requirements.txt            # jsonschema>=4.0
├── schemas/
│   └── manifest-schema.json        # JSON Schema draft-07 for manifest.json
├── tests/
│   ├── benchmarks/                 # Harness effectiveness benchmark suite
│   │   ├── run.py                  # Entry point: python tests/benchmarks/run.py
│   │   ├── runner.py               # 6 scenario implementations
│   │   └── report.py               # Metrics + formatted report
│   └── scenarios/                  # 5 integration scenario fixtures
│       ├── 01-happy-path/
│       ├── 02-retry-then-succeed/
│       ├── 03-crash-recovery/      # pre-crash-manifest.json + pre-crash-log.jsonl
│       ├── 04-crew-consultation/
│       └── 05-cli-state-machine/   # test-transitions.sh (automated)
├── docs/
│   ├── criteria-cookbook.md        # 30+ acceptance criteria examples by task type
│   ├── events.md                   # Mission log event catalog
│   ├── crew-consultation.md        # Escalation protocol (3+ failures)
│   ├── design.md                   # Architecture decisions
│   └── templates/
│       ├── commit-style.md         # Commit message format
│       ├── phase-complete.md       # Phase completion report template
│       └── debrief.md              # Mission debrief template
├── adapters/                       # Platform-specific agent versions
│   ├── claude-code/                # Claude Code adapter (CLAUDE.md + Houston)
│   ├── cursor/                     # Cursor adapter (.cursor/rules + Houston)
│   ├── copilot/                    # GitHub Copilot adapter (README)
│   └── generic/                    # Plain-markdown versions of Houston + FlightPlan
├── v1-assessment.md                # Post-mortem of the v1 prompt-only approach
├── v2-assessment.md                # Assessment of current v2 implementation
├── v2-improvements-spec.md         # v2 design rationale and original spec
└── v3-improvements-spec.md         # Next iteration roadmap (critical fixes + features)
```

---

## The 8-Agent Crew

Each agent has one strict job — no job leakage.

| Agent | Codename | Role | Invoked By |
|-------|----------|------|------------|
| `Houston` | THE DIRECTOR | Orchestrates the mission — never implements | User |
| `FlightPlan` | THE NAVIGATOR | Researches codebase, produces `plan.md` | User |
| `FlightCheck` | THE INSPECTOR | Verifies acceptance criteria → GO/NO-GO | Houston |
| `Booster` | THE PROPULSION ENGINEER | TDD backend implementation | Houston |
| `Payload` | THE PAYLOAD SPECIALIST | TDD frontend/UI implementation | Houston |
| `QualityGate` | THE FLIGHT SURGEON | Code health review → CLEARED/CHANGES_REQUESTED | Houston |
| `DeepScan` | THE ANALYST | Deep codebase research and pattern analysis | Houston / FlightPlan |
| `Recon` | THE SCOUT | Fast codebase mapping (parallel sweeps, read-only) | FlightPlan / Houston |

**Houston's delegation rules (enforced in its agent file):**
- Never load source code itself — delegate to Recon or DeepScan
- Pass only what each agent needs (avoid context overflow)
- Deploy Recon before large tasks; run multiple Recon/DeepScan agents in parallel for independent research
- Booster and Payload get: task description + acceptance criteria + file paths + any `user_guidance` + `failure_log`

**Agent auto-assignment from plan parser:**
- Tasks whose title contains frontend keywords (`ui`, `frontend`, `component`, `view`, `page`, `style`, `css`, `react`, `vue`, `svelte`, `angular`) → `Payload-subagent`
- All other tasks → `Booster-subagent`

---

## Data Architecture

Two files are the mission's single source of truth.

### `manifest.json`

Validated against `schemas/manifest-schema.json` on init. Written atomically (tempfile + `os.replace`).

```json
{
  "mission": "string",
  "plan_source": "relative/path/to/plan.md",
  "created_at": "2026-06-21T12:00:00Z",
  "updated_at": "2026-06-21T12:05:00Z",
  "tasks": [
    {
      "id": "task-1",            // pattern: ^task-[0-9]+[a-z]?$  (task-3a after split)
      "title": "string",
      "description": "string",
      "phase": 1,
      "status": "pending",       // see state machine below
      "depends_on": [],          // list of task IDs
      "acceptance_criteria": ["criterion 1", "criterion 2"],  // ≥2 required
      "assigned_agent": "Booster-subagent",
      "attempt_count": 0,        // increments on each 'failed' transition
      "verification_result": null,  // null | "GO" | {"result":"GO","agent":"...","timestamp":"...","attempt":N}
      "user_guidance": null,     // string from crew consultation; null otherwise
      "failure_log": [],         // [{attempt, timestamp, summary}] grows on each failure
      "history": []              // [{timestamp, from_status, to_status, agent}]
    }
  ]
}
```

### `mission-log.jsonl`

Append-only event stream. One JSON object per line. Written by `missionctrl log` and certain CLI commands. The `read_log()` function discards malformed final lines (crash-safe).

Key events: `mission_started`, `mission_resumed`, `mission_completed`, `task_started`, `task_completed`, `task_failed`, `task_scrubbed`, `step_entered`, `step_completed`, `verification_recorded`, `user_input_requested`, `user_input_received`.

Full event catalog: `docs/events.md`

---

## Task State Machine

Valid transitions only — `missionctrl transition` exits with code 3 on invalid attempts.

```
pending → in-progress → review → verification ──→ done  (requires GO from 'verify')
                                              │
                                              └→ failed → in-progress  (retry, attempt_count ≤ 3)
                                                       ↘
                                                        → awaiting-user-input → in-progress | scrubbed
```

**Important behaviors:**
- `done` is gated: `missionctrl verify <id> --result GO` must be recorded while the task is in `verification` before `transition <id> done` will succeed (exits 3 otherwise).
- Entering `in-progress` clears `verification_result` to `null` — a stale GO cannot carry over across retries.
- `failed` increments `attempt_count`.
- `awaiting-user-input → in-progress` with `--user-guidance` resets `attempt_count` to 0.

---

## CLI Command Reference

All commands take `--manifest <path>` to override the default `manifest.json`.
Log file defaults to the same directory as the manifest, named `mission-log.jsonl`.

```bash
missionctrl init <plan.md> [--output-dir <dir>]
  # Parse plan.md → manifest.json + schema validate
  # Output dir defaults to plan file's directory
  # Prints task table to stdout
  # Exit codes: 0 ok, 1 validation error, 2 file not found

missionctrl status [--manifest <path>]
  # Task counts per status, current/next task, last log event

missionctrl transition <task-id> <new-status> [--manifest <path>]
                        [--failure-details "..."]   # populates failure_log
                        [--user-guidance "..."]     # sets user_guidance field
                        [--agent "AgentName"]       # recorded in history entry
  # Validated state transition; atomic manifest write
  # Exit codes: 0 ok, 1 task not found, 2 file not found, 3 invalid transition

missionctrl verify <task-id> --result <GO|NO-GO> [--manifest <path>]
                   [--evidence "short summary"]
                   [--agent "FlightCheck-subagent"]
  # Record FlightCheck artifact; task must be in 'verification' status
  # This is the MANDATORY gate before 'done' — call before transitioning to done
  # Exit codes: 0 ok, 1 validation error, 2 file not found

missionctrl log <event-type> [--task-id <id>] [--data '{"key":"val"}'] [--manifest <path>]
  # Append one JSONL event; warns on unknown event types

missionctrl recover [--manifest <path>] [--log <path>]
  # Reconstruct mission state from log + manifest cross-reference
  # Prints: completed tasks, in-progress task, awaiting-input task, interrupted step, inconsistencies

missionctrl validate [--manifest <path>]
  # Schema validation + custom checks (depends_on refs exist, ≥2 criteria per task)
  # Exit codes: 0 pass, 1 fail, 2 file not found

missionctrl split <task-id> --into '["Sub A","Sub B"]' [--manifest <path>]
  # Scrubs original task; inserts sub-tasks task-Na, task-Nb with MANUAL placeholder criteria
  # Sub-task IDs: original + suffix letter (task-1 → task-1a, task-1b)
  # WARNING: sub-tasks get placeholder criteria — update them before running FlightCheck

missionctrl levels [--manifest <path>]
  # Topological level assignment for active (non-done, non-scrubbed) tasks
  # Level 0 = no dependencies; Level N = max(deps) + 1
  # Outputs grouped table; Houston uses this for parallel execution (up to 3 per level)
```

**Exit codes:** `0` = success, `1` = validation error, `2` = file not found, `3` = invalid transition

---

## How a Mission Runs

### Phase 0 — Pre-flight
Houston runs `missionctrl recover` on startup. If an existing mission is detected, it presents the recovery state and waits for user choice (Resume / Re-run / Restart).

### Phase 1 — Manifest Creation
```bash
missionctrl init <plan.md>
missionctrl log mission_started --data '{"plan":"<path>","total_tasks":<N>}'
missionctrl levels              # determine execution order
# Present task summary → wait for user GO
```

### Phase 2 — Mission Execution
`missionctrl levels` determines order. Tasks at the same level run in parallel (up to 3). All tasks in a level must reach `done` or `scrubbed` before the next level begins.

**Per-task pipeline:**
```
① transition <id> in-progress          (Houston)
② DeepScan if complex or >3 files      (optional)
③ Booster or Payload: TDD implement    (log: step_entered, step_completed)
④ transition <id> review               (Houston)
⑤ QualityGate: CLEARED or CHANGES_REQUESTED
   └─ CHANGES_REQUESTED → loop back to ③ (doesn't count as verification attempt)
⑥ transition <id> verification         (Houston)
⑦ FlightCheck: verify acceptance criteria → GO or NO-GO
⑧ verify <id> --result GO|NO-GO        (MANDATORY — records artifact)
   ├─ GO:    transition <id> done       (succeeds because GO was recorded in ⑧)
   ├─ NO-GO (attempt ≤ 3): transition <id> failed → retry from ③
   └─ NO-GO (attempt > 3): transition <id> awaiting-user-input → crew consultation
```

### Phase 3 — Mission Debrief
```bash
missionctrl log mission_completed --data '{"summary":{"done":<N>,"scrubbed":<M>}}'
# Write debrief using docs/templates/debrief.md
```

### Crew Consultation (3+ failures)
When `attempt_count > 3`, Houston halts and presents a dialog with options:
1. **New flight vector** — user provides revised instructions → `transition <id> in-progress --user-guidance "..."`
2. **Break into smaller burns** — `missionctrl split <id> --into '["A","B"]'`
3. **Adjust criteria** — update criteria in manifest directly, then retry
4. **Abort** → `transition <id> scrubbed`

See `docs/crew-consultation.md` for the full dialog template.

---

## Flight Plan Format

`missionctrl init` calls `plan_parser.parse_plan()` which expects FlightPlan's output format:

```markdown
# Flight Plan: <Mission Title>

## Phases

### Phase 1: <Phase Title>
**Objective:** <one-line description>
**Target files:** <comma-separated file paths>
**Depends on:** nothing | Phase N | Phase N, Phase M

**Acceptance Criteria:**
- [ ] <verifiable criterion 1>
- [ ] <verifiable criterion 2>

**Burn estimate:** Low | Medium | High

---

### Phase 2: <Phase Title>
**Depends on:** Phase 1
...
```

**Parser behavior:**
- `### Phase N: Title` must match exactly (regex: `^###\s+Phase\s+(\d+):\s+(.+)$`)
- `**Depends on:** Phase N` is normalized to `task-N` in the manifest
- Multiple depends: `Phase 1, Phase 2` → `["task-1", "task-2"]`
- Fewer than 2 `- [ ]` criteria → parser injects `[MANUAL]` placeholders
- Frontend detection is word-boundary based on the phase title

---

## Acceptance Criteria Rules

FlightCheck verifies these — they must be **objectively verifiable**:

| Good (machine-verifiable) | Bad (rejected) |
|--------------------------|----------------|
| `File src/auth.ts exists` | `Code is clean` |
| `Running pytest tests/test_auth.py passes with 0 failures` | `Good performance` |
| `GET /api/users returns 200 with JSON array body` | `Handles edge cases properly` |
| `npx tsc --noEmit exits with code 0` | `Follows best practices` |
| `[MANUAL] UI matches provided mockup` | `Works correctly` |

- Every task requires **≥2 criteria** (enforced by `missionctrl validate`)
- `[MANUAL]` prefix: FlightCheck marks as `MANUAL_REVIEW`, not a NO-GO trigger
- See `docs/criteria-cookbook.md` for 30+ concrete examples by task type

---

## Benchmark Suite

Six deterministic scenarios that drive the real CLI via subprocess — no AI calls needed. Validates harness mechanics.

```bash
# Run all 6 scenarios
python tests/benchmarks/run.py --cli "python /path/to/cli/missionctrl.py"

# Run a single scenario
python tests/benchmarks/run.py --scenario crash_recovery

# Machine-readable JSON output (for CI)
python tests/benchmarks/run.py --json

# Tune scenario sizes
python tests/benchmarks/run.py --throughput-tasks 20 --scale-tasks 50
```

| Scenario | What it validates |
|----------|------------------|
| `throughput` | Happy-path transitions/sec across N tasks |
| `retry_resilience` | Retry path correctness and overhead calculation |
| `crash_recovery` | Crash → recover → resume pipeline integrity |
| `dependency_resolution` | DAG level assignment accuracy (5-task, 3-level DAG) |
| `scale` | Manifest I/O degradation under 30+ tasks |
| `guard_accuracy` | 17 invalid transitions all correctly rejected (exit 1 or 3) |

Current results (2026-06-21): **6/6 PASS** at 14.5 transitions/sec throughput.

---

## Key Modules

| Module | Key exports | Notes |
|--------|-------------|-------|
| `lib/state_machine.py` | `validate(from, to)`, `check_done_guard(task)`, `VALID_TRANSITIONS` | Raises `InvalidTransitionError`; `check_done_guard` enforces the GO gate |
| `lib/manifest.py` | `read_manifest(path)`, `write_manifest(path, data)`, `find_task(manifest, id)` | `write_manifest` uses `tempfile.mkstemp` + `os.replace` for atomicity |
| `lib/log.py` | `append_event(path, event_type, task_id, data)`, `read_log(path)`, `KNOWN_EVENTS` | `read_log` discards malformed last line (crash-safe) |
| `lib/recovery.py` | `recover(manifest_path, log_path)` | Returns `{completed_tasks, in_progress_task, awaiting_input_task, interrupted_step, inconsistencies}` |
| `lib/plan_parser.py` | `parse_plan(md_text, plan_source)`, `extract_mission_title(md_text)` | Returns list of task dicts ready for manifest |

---

## Platform Adapters

`adapters/` contains platform-specific versions of the agent files:

| Adapter | Files | Notes |
|---------|-------|-------|
| `claude-code/` | `CLAUDE.md` + `agents/Houston.agent.md` | Optimized for Claude Code CLI; CLAUDE.md is the adapter's system prompt |
| `cursor/` | `.cursor/rules` + `agents/Houston.agent.md` | Cursor IDE rules format |
| `copilot/` | `README.md` | GitHub Copilot integration notes |
| `generic/` | `Houston.md` + `FlightPlan.md` | Plain-markdown versions for any AI assistant |

The canonical agent definitions live in `agents/`. Adapters are derived from these.

---

## Known Issues & v3 Roadmap

See `v3-improvements-spec.md` for full details. Priority order: C1 → C2 → C3 → H4–H6 → M7.

**Critical fixes (must ship first):**
- **C1** — `cmd_transition` emits spurious `step_completed` log events on every call (log pollution). Fix: remove the `append_event` call; make logging opt-in via `--log-event` flag.
- **C2** — `pip install -e .` is broken due to `setup.py` / `find_packages()` structure. Fix: restructure as a proper package (`cli/missionctrl/__init__.py`, `__main__.py`).
- **C3** — No file locking on manifest writes; parallel task transitions can clobber each other. Fix: add `fcntl.flock()` (Unix) / `msvcrt.locking()` (Windows) around read-modify-write.

**High-value improvements:**
- **H4** — Add `--json` flag to `status`, `levels`, `validate`, `recover`, `init` for machine-readable output (Houston needs this for reliable data extraction).
- **H5** — Add `missionctrl recover --fix` to auto-reconcile manifest with log after a crash.
- **H6** — `missionctrl split` currently generates `[MANUAL]` placeholder criteria. Add `--criteria-a`/`--criteria-b` flags or a `missionctrl set-criteria` command.

**Major feature:**
- **M7** — Automated e2e tests (`tests/e2e/`) with a mock LLM runner that replays scripted agent responses against the real CLI — no network required.

**Minor fixes:** cycle detection in `levels`, `--json` on `log` errors for unknown events, post-write schema validation in `transition`, frontend heuristic word-boundary fix in `plan_parser.py`.
