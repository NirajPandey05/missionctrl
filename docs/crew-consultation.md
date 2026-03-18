# Crew Consultation Protocol

When a task reaches NO-GO after 3 attempts, Houston halts automated processing and initiates crew consultation.

## When to Escalate

- Task `attempt_count > 3` after FlightCheck returns NO-GO
- Run: `missionctrl transition <task-id> awaiting-user-input --failure-details "<summary>"`
- Run: `missionctrl log user_input_requested --task-id <task-id>`
- Then display the consultation dialog below

## Consultation Dialog

```
┌──────────────────────────────────────────────────────────┐
│ 🚨 Mission Alert — Task <task-id> NO-GO after 3 attempts │
│                                                            │
│ Title: <task title>                                        │
│ Description: <task description>                            │
│                                                            │
│ Acceptance Criteria:                                       │
│   1. <criterion 1>                                         │
│   2. <criterion 2>                                         │
│                                                            │
│ Flight Recorder (failure history):                         │
│   Attempt 1: <failure_log[0] summary>                      │
│   Attempt 2: <failure_log[1] summary>                      │
│   Attempt 3: <failure_log[2] summary>                      │
│                                                            │
│ Pattern analysis: <your analysis of recurring issues>      │
│                                                            │
│ Options:                                                   │
│   1. New flight vector — provide revised instructions      │
│   2. Break into smaller burns — split into sub-tasks       │
│   3. Adjust success criteria — provide revised criteria    │
│   4. Abort task — skip and continue mission                │
└──────────────────────────────────────────────────────────┘
```

## Handling Each Option

### Option 1: New flight vector
```bash
missionctrl transition <task-id> in-progress \
  --user-guidance "<user's revised instructions>" \
  --agent "crew-consultation"
missionctrl log user_input_received --task-id <task-id> \
  --data '{"action":"new_vector","guidance":"<text>"}'
```
Re-enter pipeline at boost step. Pass BOTH `user_guidance` AND `failure_log` to implementer.

### Option 2: Break into smaller burns
```bash
missionctrl split <task-id> --into '["Sub-task A title", "Sub-task B title"]'
missionctrl log task_scrubbed --task-id <task-id> --data '{"reason":"split"}'
missionctrl log user_input_received --task-id <task-id> --data '{"action":"split"}'
```
Continue with the first new sub-task.

### Option 3: Adjust success criteria
Update `manifest.json` task's `acceptance_criteria` array with revised criteria.
```bash
missionctrl transition <task-id> in-progress --agent "crew-consultation"
missionctrl log user_input_received --task-id <task-id> \
  --data '{"action":"adjust_criteria"}'
```

### Option 4: Abort task
```bash
missionctrl transition <task-id> scrubbed --agent "crew-consultation"
missionctrl log task_scrubbed --task-id <task-id> --data '{"reason":"crew_decision"}'
missionctrl log user_input_received --task-id <task-id> --data '{"action":"abort"}'
```
Continue to next task.
