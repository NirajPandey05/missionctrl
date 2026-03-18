# MissionCtrl — Design Document

## Origin

MissionCtrl extends [Copilot Atlas](https://github.com/bigguy345/Github-Copilot-Atlas) with
harness engineering: structured task tracking, crash recovery, acceptance verification,
and human-in-the-loop escalation.

## Agent Name Mapping (from Copilot Atlas)

| Original (Atlas) | MissionCtrl | Callsign |
|---|---|---|
| Atlas | Houston | Mission Director |
| Prometheus | FlightPlan | Navigator |
| Oracle | DeepScan | Analyst |
| Explorer | Recon | Scout |
| Sisyphus | Booster | Propulsion Engineer |
| Code-Review | QualityGate | Flight Surgeon |
| Frontend-Engineer | Payload | Payload Specialist |
| *(new)* TaskCreator | Manifest | Load Master |
| *(new)* TaskState | Telemetry | Flight Engineer |
| *(new)* Verifier | FlightCheck | Inspector |

## New Artifacts

| Artifact | Purpose | Written By |
|---|---|---|
| `manifest.json` | Structured task tracking with lifecycle, criteria, history | Manifest (create), Telemetry (update) |
| `mission-log.jsonl` | Append-only flight recorder for crash recovery | Houston |
| `*-debrief.md` | Final mission report | Houston |

## State Machine

```
pending → in-progress → review → verification → done
                ↑                       │
                └── failed ◄────────────┘
                  (retry ≤ 3)
                       │
                       ▼ (> 3)
              awaiting-user-input
                    │          │
                    ▼          ▼
              in-progress    scrubbed
```

## Key Design Decisions

1. **JSONL over JSON for the flight recorder** — append-only writes are crash-safe. A partial write loses at most the last line, not the whole file.

2. **Telemetry is a separate agent** — state transitions need strict validation. Separating this from Houston keeps the orchestrator thin and prevents accidental state corruption.

3. **FlightCheck is distinct from QualityGate** — code review (quality/style) and acceptance verification (functional correctness) are separate concerns. Code can be clean but wrong, or ugly but correct.

4. **3-attempt threshold before crew consultation** — enough retries to handle transient issues, not so many that the agent loops on a fundamentally broken approach.

5. **Platform-agnostic design** — no hardcoded `model:` fields in frontmatter. The YAML frontmatter is used by systems that support it; the markdown body works as plain instructions for any LLM.
