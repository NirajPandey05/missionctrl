# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## What This Repo Is

**MissionCtrl** is a multi-agent orchestration framework that adds engineering-grade reliability to AI-assisted software development. v2 combines markdown agent definition files (`.agent.md`) with a deterministic Python CLI (`missionctrl`) that enforces state machine transitions, atomic manifest writes, and crash recovery.

## Build System (v2)

```bash
# Install the CLI
cd cli && pip install -e .

# Run unit tests
cd cli && pytest tests/ -v

# Verify CLI works
missionctrl --help
```

Single dependency: `jsonschema>=4.0`. Python 3.8+ required.

## The 8-Agent Crew

Each agent has one strict job — no job leakage. Manifest and Telemetry agents from v1 are replaced by the `missionctrl` CLI.

| Agent | Role | Invoked By |
|-------|------|------------|
| `Houston` | Mission Director — orchestrates everything, never implements | User |
| `FlightPlan` | Navigator — produces `plan.md` from research | User |
| `FlightCheck` | Inspector — verifies acceptance criteria (GO/NO-GO) | Houston |
| `Booster` | Propulsion — TDD implementation | Houston |
| `Payload` | Payload Specialist — frontend implementation | Houston |
| `QualityGate` | Flight Surgeon — code quality review | Houston |
| `DeepScan` | Analyst — deep codebase research | Houston / FlightPlan |
| `Recon` | Scout — fast codebase mapping | FlightPlan |

## Data Architecture

Two files serve as the mission's single source of truth:

**`manifest.json`** — current task state snapshot, validated against `schemas/manifest-schema.json`:
- Tasks with: id, title, description, phase, status, acceptance criteria, attempt count, failure log, dependency list

**`mission-log.jsonl`** — append-only event stream for crash recovery:
- Events: `mission_started`, `task_started`, `step_entered`, `step_completed`, `task_completed`, `task_failed`, `mission_completed`, `mission_resumed`

## Task State Machine

Valid transitions only (enforced by `missionctrl transition` — invalid transitions exit with code 3):

```
pending → in-progress → review → verification → done
                                              ↓
                                           failed → in-progress (retry, ≤3 attempts)
                                           failed → awaiting-user-input (>3 attempts)
                                     awaiting-user-input → in-progress | scrubbed
```

## How a Mission Runs

1. **User:** `@FlightPlan Chart a flight plan for <feature>` → produces `plan.md`
2. **User:** `@Houston Execute the flight plan at <plan.md>`
3. **Houston** runs the pipeline for each task:
   - CLI: `missionctrl init plan.md` → `manifest.json`
   - CLI: `missionctrl transition <id> in-progress`
   - DeepScan (if research needed)
   - Booster or Payload: implement (TDD)
   - CLI: `missionctrl transition <id> review`
   - QualityGate: code health check
   - CLI: `missionctrl transition <id> verification`
   - FlightCheck: verify acceptance criteria → GO or NO-GO
   - CLI: `missionctrl verify <id> --result <GO|NO-GO>` (records the artifact that gates `done`)
   - On GO: `missionctrl transition <id> done` (refused unless a GO was recorded), Houston generates commit
   - On NO-GO (≤3 failures): retry with failure context
   - On NO-GO (>3 failures): HOLD — crew consultation with user

## Acceptance Criteria Rules

FlightCheck verifies these — they must be objectively verifiable:
- **Good:** "File X exists", "Test Y passes", "API returns 200 with JSON schema Z"
- **Bad:** "Clean code", "Good performance", "Handles edge cases properly"
- Every task needs ≥2 criteria; manual-only checks are tagged `[MANUAL]`
- See `docs/criteria-cookbook.md` for 30+ concrete examples by task type

## CLI Commands

```bash
missionctrl init <plan.md>                         # Parse plan → manifest.json
missionctrl status [--manifest <path>]             # Task counts + last log event
missionctrl transition <id> <status> [--manifest]  # Validated state transition (exit 3 on invalid)
missionctrl verify <id> --result <GO|NO-GO>        # Record FlightCheck result; gates 'done' (exit 3 if missing)
missionctrl log <event> [--task-id] [--data]       # Append JSONL event
missionctrl recover [--manifest] [--log]           # Crash recovery
missionctrl validate [--manifest]                  # Schema + custom checks
missionctrl split <id> --into '["A","B"]'          # Split task into sub-tasks
missionctrl levels [--manifest]                    # Dependency levels for parallel execution
```

**Exit codes:** 0 = success, 1 = validation error, 2 = file not found, 3 = invalid transition

## Key Files

- `agents/Houston.agent.md` — the orchestrator (~170 lines)
- `agents/FlightPlan.agent.md` — planning agent
- `agents/FlightCheck-subagent.agent.md` — acceptance verification
- `cli/missionctrl.py` — CLI entry point
- `cli/lib/` — state_machine, manifest, log, recovery, plan_parser modules
- `cli/tests/` — pytest unit tests
- `schemas/manifest-schema.json` — JSON Schema for manifest validation
- `docs/criteria-cookbook.md` — 30+ acceptance criteria examples
- `docs/events.md` — mission log event catalog
- `docs/crew-consultation.md` — crew escalation protocol
- `docs/templates/` — phase-complete, debrief, commit-style templates
- `tests/scenarios/` — 5 integration test scenarios
- `adapters/` — platform-specific agent versions (Claude Code, Cursor, generic)
