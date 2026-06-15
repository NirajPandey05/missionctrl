# 🚀 MissionCtrl

**A multi-agent orchestration system for AI-assisted software development.**

MissionCtrl turns a fleet of AI agents into a resilient development pipeline with **structured task tracking**, **crash recovery**, **independent verification**, and **human-in-the-loop escalation** — so your AI coding sessions don't lose progress, don't skip verification, and don't silently fail.

> **Platform-agnostic.** Works with GitHub Copilot, Claude Code, Cursor, Windsurf, Cline, Aider, and any tool that supports agent/prompt markdown files.

Built upon the ideas of [Copilot Atlas](https://github.com/bigguy345/Github-Copilot-Atlas) by bigguy345.

---

## The Problem

AI-assisted coding has two fundamental reliability issues:

1. **No memory.** Session crashes, timeouts, or context limits wipe all progress. The agent restarts from zero.
2. **No accountability.** The agent implements code but never verifies whether it actually meets the requirements. Tasks are marked "done" based on vibes, not evidence.

## The Solution

MissionCtrl adds mission-grade engineering to AI agent workflows:

| Feature | How It Works |
|---------|-------------|
| **Manifest tracking** | Every task lives in `manifest.json` with status, criteria, attempts, and failure history — on disk, surviving crashes |
| **Flight recorder** | `mission-log.jsonl` logs every step so Houston can resume from the exact interruption point |
| **Independent verification** | FlightCheck inspects each acceptance criterion by running tests and tracing code — separate from code review |
| **Human-in-the-loop** | After 3 failed attempts, Houston stops and asks you for guidance instead of retrying the same broken approach |

---

## Architecture

```
You (the crew)
 │
 ▼
FlightPlan (NAVIGATOR)
 ├─ @Recon (parallel codebase sweep)
 ├─ @DeepScan (deep analysis)
 └─ Writes plan.md → offers handoff to Houston
       │
       ▼
Houston (MISSION DIRECTOR)
 │
 ├─ PRE-FLIGHT: Check for existing session → resume or start fresh
 │
 ├─ MANIFEST: missionctrl init plan.md → manifest.json
 │
 ├─ EXECUTE: For each task (respecting dependency levels):
 │    ├─ missionctrl transition <id> in-progress
 │    ├─ @DeepScan (if research needed)
 │    ├─ @Booster or @Payload (TDD implement)
 │    ├─ missionctrl transition <id> review
 │    ├─ @QualityGate (code health check)
 │    ├─ missionctrl transition <id> verification
 │    ├─ @FlightCheck (acceptance criteria inspection)
 │    │
 │    ├─ ✅ GO → "done" → commit message
 │    ├─ ❌ NO-GO (≤3 attempts) → retry with failure context
 │    └─ 🚨 NO-GO (>3 attempts) → HOLD → ask crew for guidance
 │
 └─ DEBRIEF: Final report + audit trail
```

---

## The Crew

| Callsign | Agent File | Role |
|----------|-----------|------|
| **Houston** | `Houston.agent.md` | Mission Director — orchestrates everything |
| **FlightPlan** | `FlightPlan.agent.md` | Navigator — researches and writes the plan |
| **FlightCheck** | `FlightCheck-subagent.agent.md` | Inspector — verifies acceptance criteria independently |
| **DeepScan** | `DeepScan-subagent.agent.md` | Analyst — deep codebase and documentation research |
| **Recon** | `Recon-subagent.agent.md` | Scout — fast parallel codebase sweep |
| **Booster** | `Booster-subagent.agent.md` | Propulsion Engineer — TDD code implementation |
| **QualityGate** | `QualityGate-subagent.agent.md` | Flight Surgeon — code health and quality review |
| **Payload** | `Payload-subagent.agent.md` | Payload Specialist — frontend/UI implementation |

---

## Key Concepts

### Mission Manifest (`manifest.json`)

The central tracking file. Every task has:

- **Acceptance criteria** — 2+ objectively verifiable conditions per task
- **Status** — tracks through `pending → in-progress → review → verification → done`
- **Attempt counter** — how many implement→verify cycles have been tried
- **Failure log** — detailed record of what went wrong on each attempt
- **Dependency graph** — which tasks must complete first
- **Audit history** — timestamped log of every state transition

Schema: [`schemas/manifest-schema.json`](schemas/manifest-schema.json)

### Flight Recorder (`mission-log.jsonl`)

Append-only event log for crash recovery. If the session dies:

1. On restart, Houston reads the log and reconstructs exact state
2. Presents you with: resume / re-run current task / restart options
3. Completed tasks are never re-run
4. Interrupted steps can be resumed mid-task

JSONL format is crash-safe — a partial write only corrupts the last line, which is discarded.

### Crew Consultation (Human-in-the-Loop)

When a task fails FlightCheck 3 consecutive times:

1. Houston **stops** and presents the full flight recorder for that task
2. You see every attempt's failure details and pattern analysis
3. Four options:
   - **New flight vector** — provide revised instructions
   - **Break into smaller burns** — split into sub-tasks
   - **Adjust success criteria** — provide revised criteria
   - **Abort task** — skip and continue
4. Your guidance is stored in the manifest and passed to Booster on retry
5. State is checkpointed — even if you return hours later, Houston picks up where it stopped

### Task Lifecycle

```
pending → in-progress → review → verification → done
                ↑                       │
                └── failed ◄────────────┘
                  (retry, attempt ≤ 3)
                       │
                       ▼ (attempt > 3)
              awaiting-user-input
                    │          │
                    ▼          ▼
              in-progress    scrubbed
          (crew provides    (crew says
           guidance)         abort)
```

---

## Setup

### Prerequisites

- Python 3.8+ (for the CLI enforcement layer)
- An AI coding assistant that supports custom agent/prompt markdown files
- A GitHub Copilot, Claude, or similar AI subscription

### Installation

```bash
git clone https://github.com/YOUR_USERNAME/missionctrl.git
```

### Install the CLI

The `missionctrl` CLI enforces state machine transitions, writes manifest.json atomically, and manages the crash-recovery log. It replaces the v1 Manifest and Telemetry prompt-based agents.

```bash
cd missionctrl/cli
pip install -e .

# Verify
missionctrl --help
```

> **PATH note:** If `missionctrl` is "command not found" after install (pip warns the
> Scripts dir isn't on PATH), either add that dir to PATH or just invoke the CLI as a
> module — `python -m missionctrl <command>` — which works everywhere without PATH changes.

**Run unit tests:**
```bash
cd missionctrl/cli
pytest tests/ -v
```

Then follow your platform's instructions below.

---

### GitHub Copilot (VS Code / VS Code Insiders)

1. **Copy agent files** to your VS Code prompts directory:

   | OS | Path |
   |----|------|
   | Windows | `%APPDATA%\Code - Insiders\User\prompts\` |
   | macOS | `~/Library/Application Support/Code - Insiders/User/prompts/` |
   | Linux | `~/.config/Code - Insiders/User/prompts/` |

   ```bash
   cp agents/*.agent.md ~/.config/Code\ -\ Insiders/User/prompts/
   ```

2. **Enable settings** in VS Code:

   ```json
   {
     "chat.customAgentInSubagent.enabled": true,
     "github.copilot.chat.responsesApiReasoningEffort": "high"
   }
   ```

3. **Set models** (optional — edit the `model:` field in each agent's frontmatter):

   | Role | Recommended |
   |------|-------------|
   | Directors (Houston, FlightPlan) | Claude Sonnet 4.5, GPT-5.2 |
   | Engineers (Booster, Payload) | Claude Sonnet 4.5 |
   | Analysts (DeepScan) | Claude Sonnet 4.5, GPT-5.2 |
   | Fast ops (Recon, Telemetry) | Gemini 3 Flash, GPT-4.1 |
   | Inspectors (QualityGate, FlightCheck) | Claude Sonnet 4.5 |

4. **Launch:**
   ```
   @FlightPlan Chart a flight plan for adding user authentication with JWT
   ```

---

### Claude Code

1. **Copy to your project:**

   ```bash
   mkdir -p .claude/agents
   cp agents/*.agent.md .claude/agents/
   ```

2. **Reference in CLAUDE.md:**

   ```markdown
   When I ask you to plan a feature, follow the FlightPlan agent workflow in .claude/agents/.
   When I ask you to implement a plan, follow the Houston agent workflow in .claude/agents/.
   ```

3. **Launch:**
   ```bash
   claude "Follow the FlightPlan workflow to plan adding a user dashboard"
   ```

---

### Cursor

1. **Copy to project:**

   ```bash
   mkdir -p .cursor/agents
   cp agents/*.agent.md .cursor/agents/
   ```

2. **Add to Cursor Rules** (`.cursor/rules`):

   ```markdown
   For planning: follow FlightPlan workflow in .cursor/agents/FlightPlan.agent.md
   For implementation: follow Houston workflow in .cursor/agents/Houston.agent.md
   Always build manifest.json before implementation. Always verify with FlightCheck.
   ```

3. **Launch:**
   ```
   @FlightPlan Chart a plan for adding payment integration
   ```

---

### Windsurf

1. **Copy to project:**

   ```bash
   mkdir -p .windsurf/agents
   cp agents/*.agent.md .windsurf/agents/
   ```

2. **Add to `.windsurf/rules.md`:**

   ```markdown
   This project uses MissionCtrl agent orchestration. Definitions in .windsurf/agents/.
   Follow Houston.agent.md for implementation. Follow FlightPlan.agent.md for planning.
   ```

---

### Cline / Roo Code

1. **Copy to project:**

   ```bash
   mkdir -p .cline/agents
   cp agents/*.agent.md .cline/agents/
   ```

2. **Add to `.clinerules`:**

   ```markdown
   Use MissionCtrl workflows in .cline/agents/ for complex tasks.
   Planning: FlightPlan.agent.md | Implementation: Houston.agent.md
   ```

---

### Aider

1. **Copy to project:**

   ```bash
   mkdir -p .aider/agents
   cp agents/*.agent.md .aider/agents/
   ```

2. **Add to context:**
   ```
   /read .aider/agents/Houston.agent.md
   Follow the Houston workflow to implement docs/api-plan.md
   ```

---

### Other Tools

For any AI coding tool that supports custom prompts:

1. Copy the `.agent.md` files into your project.
2. Add the relevant file as context when starting a task.
3. The YAML frontmatter (`description`, `argument-hint`, `tools`) is used by systems that support it; the markdown body works as plain instructions for any LLM.

---

## Usage

### 1. Plan

```
@FlightPlan Chart a flight plan for adding real-time notifications
```

FlightPlan deploys Recon and DeepScan, writes a structured plan with phases and acceptance criteria, and asks for your GO.

### 2. Execute

```
@Houston Execute the flight plan at .missionctrl/plans/notifications/plan.md
```

Houston checks for existing sessions, builds the manifest, and runs each task through the full pipeline.

### 3. Handle Failures

If a task goes NO-GO 3 times:

```
🚨 Mission Alert — Task task-3 NO-GO after 3 attempts

Title: Implement WebSocket event handler
Flight Recorder:
  Attempt 1: ws.on('message') handler throws on malformed JSON
  Attempt 2: JSON parsing added but connection drops aren't handled
  Attempt 3: Reconnection logic added but test times out

Options:
  1. New flight vector — provide revised instructions
  2. Break into smaller burns — split into sub-tasks
  3. Adjust success criteria — modify criteria
  4. Abort task — skip and continue
```

### 4. Resume After Crash

Just re-invoke Houston with the same plan:

```
🔄 Existing mission detected
Progress: 4 of 7 tasks completed
Interrupted at: task-5, step: boost

Options:
  1. Resume from task-5 (recommended)
  2. Re-run task-5 from scratch
  3. Restart entire mission
```

---

## Project Structure

```
missionctrl/
├── agents/
│   ├── Houston.agent.md              # Mission Director (orchestrator)
│   ├── FlightPlan.agent.md           # Navigator (planner)
│   ├── Manifest-subagent.agent.md    # Load Master (plan → tasks)
│   ├── Telemetry-subagent.agent.md   # Flight Engineer (state machine)
│   ├── FlightCheck-subagent.agent.md # Inspector (verification)
│   ├── DeepScan-subagent.agent.md    # Analyst (deep research)
│   ├── Recon-subagent.agent.md       # Scout (fast sweep)
│   ├── Booster-subagent.agent.md     # Propulsion (TDD implementation)
│   ├── QualityGate-subagent.agent.md # Flight Surgeon (code review)
│   └── Payload-subagent.agent.md     # Payload Specialist (frontend)
├── schemas/
│   └── manifest-schema.json          # JSON Schema for manifest.json
├── docs/
│   └── modification-plan.md          # Design document
├── LICENSE
└── README.md
```

### Runtime Artifacts (generated during missions)

```
<plan-directory>/
├── <mission>-plan.md               # Written by FlightPlan
├── manifest.json                   # Built by Manifest, updated by Telemetry
├── mission-log.jsonl               # Flight recorder (append-only, by Houston)
├── <mission>-phase-1-complete.md   # Per-task completion reports
└── <mission>-debrief.md            # Final mission debrief
```

---

## Customization

### Add a Specialist

Create a new `.agent.md` file:

```yaml
---
description: What this specialist does
argument-hint: When to deploy (e.g., "Analyze database schema")
tools: ['search', 'usages', 'edit', 'runCommands']
---
```

Then register it in Houston's crew roster and define when it's deployed.

### Adjust the Retry Threshold

Default: 3 attempts before crew consultation. Change in `Houston.agent.md` (where it checks `attempt_count > 3`) and `Telemetry-subagent.agent.md` (where it validates the `awaiting-user-input` transition).

### Change Models

Each agent's YAML frontmatter can include a `model:` field. The prompts are model-agnostic — adjust based on your platform and cost preferences:

- **Directors** (Houston, FlightPlan): Strong reasoning model
- **Engineers** (Booster, Payload): Strong coding model
- **Fast ops** (Recon, Telemetry): Fast/cheap model
- **Inspectors** (QualityGate, FlightCheck): Strong reasoning model

---

## Credits

Built upon [Copilot Atlas](https://github.com/bigguy345/Github-Copilot-Atlas) by [bigguy345](https://github.com/bigguy345), itself inspired by [copilot-orchestra](https://github.com/ShepAlderson) and [oh-my-opencode](https://github.com/code-yeongyu/oh-my-opencode).

MissionCtrl adds the harness: manifest tracking, crash recovery via flight recorder, independent FlightCheck verification, and crew consultation (human-in-the-loop) — turning agent-assisted coding from "hope it works" into a repeatable, resilient pipeline.

---

## License

MIT — See [LICENSE](LICENSE) for details.
