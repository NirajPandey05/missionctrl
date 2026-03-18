# MissionCtrl v2 — Improvement Specification

## Repository

```
https://github.com/YOUR_USERNAME/missionctrl
```

## Context

MissionCtrl v1.0 is a multi-agent orchestration system for AI-assisted software development. It consists of 10 agent prompt files (`.agent.md`), a JSON schema, and a README. The system uses a mission control theme where Houston (orchestrator) coordinates specialized agents through a plan → task creation → implement → review → verify → done pipeline.

**v1.0 has no code — only prompt files.** All enforcement (state validation, JSON manipulation, crash recovery, schema checking) depends entirely on LLMs following natural language instructions. v2 adds a real enforcement layer.

## v2 Improvements — Ordered by Priority

---

### IMPROVEMENT 1: Build a CLI Enforcement Tool

**Problem:** v1 relies on LLMs to do JSON file manipulation, state machine validation, JSONL log parsing, and schema validation. LLMs are unreliable at all of these. One bad JSON write corrupts the entire manifest.

**Solution:** Create a Python CLI tool called `missionctrl` that handles all mechanical operations. Agents call this tool via `runCommands` instead of editing files directly.

**Why Python over Node.js:**
- **Pre-installed everywhere.** Python ships with macOS and most Linux distros. Node.js does not. When an agent runs `runCommands: missionctrl transition task-1 in-progress`, the CLI must just work — requiring `npm install` first is a friction point that can break agent workflows.
- **Lighter dependency footprint.** The only external dependency is `jsonschema` (single `pip install`, no dependency tree). A Node equivalent needs `package.json`, `node_modules/`, and typically multiple packages for arg parsing, schema validation, etc.
- **More robust JSON/file handling.** Python's `json` module and `os.rename()` (atomic on POSIX) are standard library. No additional packages needed for the core operations.
- **AI agent environments favor Python.** Claude Code, Aider, and most agent frameworks run in environments where Python is already available. Node availability is less guaranteed across platforms.

**Commands to implement:**

```bash
# Initialize a new mission from a flight plan
missionctrl init <plan.md> [--output-dir <dir>]
# - Parses plan.md (expects the FlightPlan output format with ## Phases, **Acceptance Criteria:** sections)
# - Generates manifest.json with all tasks in "pending" status
# - Validates output against schemas/manifest-schema.json
# - Creates the plan directory if it doesn't exist
# - Prints task summary table to stdout

# Show current mission status
missionctrl status [--manifest <path>]
# - Reads manifest.json
# - Prints: total tasks, per-status counts, current task, next task
# - If mission-log.jsonl exists, shows last event and elapsed time

# Transition a task's status
missionctrl transition <task-id> <new-status> [--manifest <path>] [--failure-details "..."] [--user-guidance "..."] [--agent "AgentName"]
# - Validates transition against the state machine (reject invalid ones with non-zero exit + error message)
# - Updates manifest.json atomically (write to temp file, then rename — prevents corruption)
# - Appends to task.history array
# - Increments attempt_count on "failed" transitions
# - Appends to failure_log if --failure-details provided
# - Resets attempt_count on "in-progress" if --user-guidance provided
# - Prints confirmation or rejection reason to stdout

# Log an event to the flight recorder
missionctrl log <event-type> [--task-id <id>] [--data '{"key":"value"}'] [--manifest <path>]
# - Appends one JSON line to mission-log.jsonl
# - Validates event-type is one of the known types (mission_started, task_started, step_entered, step_completed, task_completed, task_failed, user_input_requested, user_input_received, task_scrubbed, mission_completed, mission_resumed)
# - Auto-adds timestamp

# Recover from a crash
missionctrl recover [--manifest <path>] [--log <path>]
# - Reads mission-log.jsonl line by line
# - Discards malformed last line (crash safety)
# - Cross-references with manifest.json
# - Prints recovery state: completed tasks, in-progress task, interrupted step, pending user input
# - Exits with code 0 if recoverable state found, code 1 if no log exists, code 2 if inconsistent

# Validate manifest against schema
missionctrl validate [--manifest <path>]
# - Validates manifest.json against schemas/manifest-schema.json
# - Checks: required fields present, status values valid, acceptance_criteria has ≥2 items, depends_on references exist
# - Prints validation result

# Split a task into sub-tasks (used during crew consultation option 2)
missionctrl split <task-id> --into '["title1", "title2"]' [--manifest <path>]
# - Marks original task as "scrubbed"
# - Creates new tasks with IDs task-Na, task-Nb (suffixed from original)
# - Copies acceptance_criteria from original, split across new tasks
# - New tasks inherit depends_on from original
# - User must manually edit the new tasks' descriptions and criteria after
```

**Technical requirements:**
- Language: Python 3.9+ (pre-installed on macOS/Linux, no setup needed in most agent environments)
- Single external dependency: `jsonschema` for manifest validation. All other functionality uses the standard library (`json`, `os`, `argparse`, `datetime`, `pathlib`, `re`, `sys`)
- Atomic file writes: always write to `<file>.tmp` then `os.rename()` — never write directly to manifest.json. `os.rename()` is atomic on POSIX systems, preventing corruption on crash
- All commands print structured output to stdout (parseable by agents) and human-readable errors to stderr
- Exit codes: 0 = success, 1 = validation error, 2 = file not found, 3 = invalid transition
- Installable via: `pip install -e cli/` (editable local install) or just `python cli/missionctrl.py` directly — both must work
- Shebang line (`#!/usr/bin/env python3`) + executable bit so it can be called as `./missionctrl` or `missionctrl` if added to PATH

**Files to create:**
```
cli/
├── missionctrl.py              # Entry point (#!/usr/bin/env python3, callable directly)
├── lib/
│   ├── __init__.py
│   ├── state_machine.py        # State transition validation logic (VALID_TRANSITIONS dict, validate function)
│   ├── manifest.py             # Manifest CRUD operations (atomic read/write, task lookup, field updates)
│   ├── log.py                  # JSONL log operations (append event, read/parse log, discard malformed tail)
│   ├── recovery.py             # Crash recovery logic (reconstruct state from log + manifest cross-reference)
│   └── plan_parser.py          # Parses FlightPlan markdown into manifest.json tasks (regex-based section extraction)
├── setup.py                    # For `pip install -e .` editable install
├── requirements.txt            # Single line: jsonschema>=4.0
└── tests/
    ├── test_state_machine.py   # Unit tests: every valid transition passes, every invalid transition raises
    ├── test_manifest.py        # Unit tests: create, read, update, atomic write, corruption recovery
    ├── test_recovery.py        # Unit tests: clean log, truncated log, missing log, inconsistent state
    └── test_plan_parser.py     # Unit tests: sample plans → expected manifest.json output
```

**Implementation notes:**
- `state_machine.py` should define transitions as a simple dict: `VALID_TRANSITIONS = {"pending": ["in-progress"], "in-progress": ["review"], ...}` — validation is a single dict lookup, not LLM reasoning.
- `manifest.py` should implement `read_manifest(path) → dict`, `write_manifest(path, data)` (atomic via tempfile + rename), `find_task(manifest, task_id) → task dict`, and `update_task(manifest, task_id, updates) → manifest`.
- `plan_parser.py` should use regex to extract: phase headers (`### Phase N: Title`), acceptance criteria (`- [ ] criterion`), file lists (`**Target files:**`), and dependency declarations (`**Depends on:**`). It does NOT need to understand the plan's meaning — it's a structural parser.
- All tests should use `pytest`. Run with: `cd cli && pytest tests/ -v`

**Agent prompt changes required after building the CLI:**
- `Houston.agent.md`: Replace all "Invoke Telemetry-subagent" instructions with `runCommands: missionctrl transition <task-id> <status>`. Replace all "Log to mission-log.jsonl" with `runCommands: missionctrl log <event>`. Replace PHASE 0 recovery logic with `runCommands: missionctrl recover`.
- `Telemetry-subagent.agent.md`: **DELETE this file entirely.** Its job is now handled by the CLI.
- `Manifest-subagent.agent.md`: **See Improvement 2** — may also be replaced by the CLI.
- `README.md`: Add CLI installation section:
  ```bash
  # Install the CLI (one-time setup)
  cd cli && pip install -e . && cd ..
  # Or without install — just run directly:
  python cli/missionctrl.py <command>
  ```

---

### IMPROVEMENT 2: Merge Manifest into FlightPlan (or CLI)

**Problem:** FlightPlan writes a structured plan with phases and acceptance criteria. Then Manifest reads that plan and rewrites essentially the same data as JSON. This is a lossy translation step that adds an agent invocation, context cost, and failure surface with no meaningful value.

**Solution (choose one — Option A recommended):**

**Option A — CLI parses the plan directly:**
- The `missionctrl init <plan.md>` command (from Improvement 1) replaces the Manifest agent entirely.
- The CLI parses the FlightPlan markdown format (## Phases, **Acceptance Criteria:** checkboxes, **Target files:**, **Depends on:**) and generates manifest.json.
- This is deterministic, instant, and cannot hallucinate task descriptions.

**Option B — FlightPlan outputs manifest.json directly:**
- Modify FlightPlan.agent.md to output both a human-readable plan.md AND a machine-readable manifest.json.
- Add the manifest.json schema to FlightPlan's prompt so it knows the exact format.
- Keep the Manifest agent for "split task" operations only (or fold that into the CLI).

**Files to modify:**
- `FlightPlan.agent.md`: If Option B, add manifest.json output instructions
- `Houston.agent.md`: Remove PHASE 1 Manifest invocation. Replace with either `missionctrl init` (Option A) or "read manifest.json from FlightPlan output" (Option B)
- `Manifest-subagent.agent.md`: Delete (Option A) or reduce to split-only agent (Option B)

---

### IMPROVEMENT 3: Shrink Houston's Prompt

**Problem:** Houston.agent.md is ~500 lines. It contains inline templates for: debrief report format, phase completion file format, git commit style, mission log event catalog, crew consultation dialog boxes, recovery dialog boxes. All of this occupies context window space on every single invocation, even though most of it is only used once per mission.

**Solution:** Extract reference material into separate files. Houston loads them on demand via `search` or `runCommands: cat <file>` only when needed.

**Files to create:**
```
docs/
├── templates/
│   ├── phase-complete.md       # Template for per-task completion files
│   ├── debrief.md              # Template for final mission debrief
│   └── commit-style.md         # Git commit message format
├── events.md                   # Mission log event catalog with field definitions
└── crew-consultation.md        # The 4-option escalation flow and dialog format
```

**Target:** Houston.agent.md under 200 lines. It should contain:
1. The crew roster (agent list)
2. The high-level mission protocol (Phase 0-3 as a concise flow, not expanded templates)
3. Context conservation rules
4. Instructions to read templates from `docs/templates/` when generating output

---

### IMPROVEMENT 4: Add Integration Tests

**Problem:** Zero evidence any of this works. No test has ever been run on any platform.

**Solution:** Create a test suite with scripted scenarios.

**Test scenarios to implement:**

```
tests/
├── scenarios/
│   ├── 01-happy-path/
│   │   ├── plan.md               # Simple 2-task plan (create a function + write tests)
│   │   ├── expected-manifest.json # What manifest.json should look like after init
│   │   └── README.md             # What to verify: both tasks reach "done", debrief generated
│   │
│   ├── 02-retry-then-succeed/
│   │   ├── plan.md               # Plan with one task that has a tricky criterion
│   │   └── README.md             # Verify: task fails once, retries, succeeds on attempt 2
│   │
│   ├── 03-crash-recovery/
│   │   ├── plan.md
│   │   ├── pre-crash-manifest.json   # Manifest with task-1 done, task-2 in-progress
│   │   ├── pre-crash-log.jsonl       # Log showing task-2 started but not completed
│   │   └── README.md                 # Verify: Houston detects existing session, offers resume
│   │
│   ├── 04-crew-consultation/
│   │   ├── plan.md               # Plan with impossible acceptance criterion
│   │   └── README.md             # Verify: fails 3x, triggers consultation, user skips
│   │
│   └── 05-cli-state-machine/
│       └── test-transitions.sh   # Script that runs every valid and invalid transition
│                                 # via `missionctrl transition` and checks exit codes
```

**For CLI tests (automated):**
- Unit tests for every `missionctrl` subcommand
- State machine tests: every valid transition succeeds, every invalid transition returns non-zero
- Crash recovery tests: various partial log files → correct recovery state
- Plan parser tests: sample plans → expected manifest.json output

**For agent tests (manual, documented):**
- Step-by-step instructions for running each scenario on GitHub Copilot
- Expected behavior at each step (what the agent should say/do)
- Known failure modes and workarounds
- Document which models pass which scenarios

---

### IMPROVEMENT 5: Implement Dependency-Level Parallel Execution

**Problem:** The README mentions parallel execution, but the actual prompts describe sequential processing. No mechanism exists for batching independent tasks.

**Solution:** Add dependency-level analysis to Houston's protocol.

**How it should work:**

1. After manifest.json is created, Houston (or the CLI) computes dependency levels:
   ```
   Level 0: tasks with no depends_on (can all run in parallel)
   Level 1: tasks depending only on Level 0 tasks
   Level 2: tasks depending on Level 0 or Level 1 tasks
   ...
   ```

2. Houston processes one level at a time. Within a level, independent tasks run in parallel (up to 3 simultaneous, matching the original Atlas system's limit).

3. All tasks in a level must reach "done" or "scrubbed" before the next level begins.

**CLI command to add:**
```bash
missionctrl levels [--manifest <path>]
# Computes and prints dependency levels:
# Level 0: task-1, task-2
# Level 1: task-3 (depends: task-1), task-4 (depends: task-2)
# Level 2: task-5 (depends: task-3, task-4)
```

**Files to modify:**
- `Houston.agent.md`: Add parallel execution instructions to PHASE 2 — process by levels, fan out within levels
- CLI: Add `levels` command and dependency analysis logic

---

### IMPROVEMENT 6: Build Platform Adapters

**Problem:** The agents use GitHub Copilot conventions (`#runSubagent`, `tools:` in YAML frontmatter, `model:` fields). Other platforms need different formats. The current "just paste the markdown" approach loses the delegation and tool-use capabilities.

**Solution:** Create platform-specific adapter directories.

**Structure:**
```
adapters/
├── copilot/
│   └── *.agent.md              # Full agents with model: fields, #runSubagent syntax, tools: arrays
├── claude-code/
│   ├── CLAUDE.md               # Project instructions referencing agent workflows
│   ├── agents/                 # Agents rewritten without YAML frontmatter, using Claude Code conventions
│   └── commands.md             # Slash commands mapping (/plan, /execute, /status)
├── cursor/
│   ├── .cursor/rules           # Cursor Rules referencing agent workflows
│   └── .cursor/agents/         # Agents adapted for Cursor's format
├── generic/
│   └── *.md                    # Plain markdown with no platform-specific syntax
└── README.md                   # Which adapter to use for which platform, compatibility notes
```

**Key differences per platform:**
- **Copilot**: Native `.agent.md` with YAML frontmatter, `#runSubagent` for delegation, `tools:` arrays
- **Claude Code**: No YAML frontmatter. Instructions go in `CLAUDE.md`. Tool use is implicit. Agent delegation = "Read the instructions in .claude/agents/Houston.agent.md and follow them"
- **Cursor**: Rules-based. Agent instructions go in `.cursor/rules` or `.cursor/agents/`. No native subagent delegation
- **Generic**: Plain markdown. User manually orchestrates by pasting the relevant agent's instructions

**Each adapter should be tested** on its target platform with at minimum the happy-path scenario from Improvement 4.

---

### IMPROVEMENT 7: Create an Acceptance Criteria Cookbook

**Problem:** The quality of the entire pipeline depends on well-written acceptance criteria. If the user or FlightPlan writes vague criteria, FlightCheck can't verify them, and the whole system degrades to the same "hope it works" approach as before. v1 has brief examples in FlightPlan.agent.md but nothing comprehensive.

**Solution:** Create `docs/criteria-cookbook.md` with 30+ concrete examples organized by task type.

**Structure:**
```markdown
# Acceptance Criteria Cookbook

## API Endpoints
- "GET /api/users returns HTTP 200 with Content-Type application/json"
- "GET /api/users/999 returns HTTP 404 with body {\"error\": \"Not found\"}"
- "POST /api/users with valid body returns HTTP 201 and Location header"
- "POST /api/users with missing 'email' field returns HTTP 400"
- "Running `npm test -- --grep 'users API'` passes with 0 failures"

## React Components
- "File src/components/UserCard.tsx exists and exports a default component"
- "Running `npm test -- --testPathPattern UserCard` passes with 0 failures"
- "UserCard renders the user's name in an h2 element (test assertion exists)"
- "UserCard shows a loading skeleton when isLoading prop is true (test assertion exists)"
- "[MANUAL] UserCard matches the mockup at docs/mockups/user-card.png"

## Database Migrations
- "Migration file exists at migrations/20260317_add_users_table.sql"
- "Running `npm run migrate:up` exits with code 0"
- "After migration, table 'users' exists with columns: id, email, name, created_at"
- "Running `npm run migrate:down` followed by `npm run migrate:up` exits with code 0 (idempotent)"

## CLI Tools
- "Running `node cli.js --help` exits with code 0 and prints usage information"
- "Running `node cli.js parse input.json` produces output.csv in the current directory"
- "Running `node cli.js parse nonexistent.json` exits with code 1 and prints error to stderr"

## Authentication
- "POST /api/auth/login with valid credentials returns HTTP 200 with a JWT token in the response body"
- "GET /api/protected without Authorization header returns HTTP 401"
- "GET /api/protected with expired JWT returns HTTP 401 with body containing 'token expired'"
- "GET /api/protected with valid JWT returns HTTP 200"

## Refactoring
- "All existing tests pass after refactoring (`npm test` exits with code 0)"
- "No new TypeScript errors introduced (`npx tsc --noEmit` exits with code 0)"
- "Function X is no longer exported from module Y (verified via search)"
- "All imports of old function X have been updated to new function Y (verified via usages search)"

## Anti-Patterns (NEVER use these)
- ❌ "Code is clean" — not verifiable
- ❌ "Works correctly" — not specific
- ❌ "Performance is good" — not measurable
- ❌ "Follows best practices" — subjective
- ❌ "Handles edge cases" — which ones?
- ❌ "Is well-tested" — how many tests? what coverage?
```

**Reference this cookbook from:**
- `FlightPlan.agent.md` — so the planner writes good criteria
- `Manifest-subagent.agent.md` (or CLI plan parser) — so it can validate criteria quality
- `FlightCheck-subagent.agent.md` — so it knows what good criteria look like

---

## Implementation Order

| Step | Improvement | Effort | Impact | Dependencies |
|------|------------|--------|--------|-------------|
| 1 | CLI Enforcement Tool | High (3-5 days) | Critical — fixes the #1 weakness | None |
| 2 | Merge Manifest into CLI | Low (1 day) | Medium — removes unnecessary agent | Requires Step 1 |
| 3 | Shrink Houston's Prompt | Medium (1-2 days) | Medium — reduces context pressure | None |
| 4 | Integration Tests | Medium (2-3 days) | High — validates everything works | Requires Step 1 |
| 5 | Parallel Execution | Low (1 day) | Low — nice-to-have for large projects | Requires Step 1 |
| 6 | Platform Adapters | High (3-5 days) | Medium — expands actual usability | Requires Steps 1-4 |
| 7 | Criteria Cookbook | Low (1 day) | Medium — improves user experience | None |

**Recommended order: 1 → 2 → 7 → 3 → 4 → 5 → 6**

Start with the CLI (fixes the critical weakness), immediately merge Manifest into it, write the cookbook (quick win), shrink Houston, then validate with tests, add parallel execution, and finally build platform adapters once the core is proven.
