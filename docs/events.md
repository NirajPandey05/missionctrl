# Mission Log Event Catalog

All events appended to `mission-log.jsonl`. Each line is independent JSON with at minimum `event` and `ts` fields.

## Event Reference

### mission_started
Logged before the first task begins.
```json
{"event":"mission_started","ts":"<ISO-8601>","plan":"<path>","manifest":"<path>","total_tasks":<N>}
```

### mission_resumed
Logged after detecting an existing log file during Phase 0.
```json
{"event":"mission_resumed","ts":"<ISO-8601>","last_completed":"<task-id>","resume_point":"<task-id>"}
```

### mission_completed
Logged after all tasks are processed.
```json
{"event":"mission_completed","ts":"<ISO-8601>","summary":{"done":<N>,"scrubbed":<M>}}
```

### task_started
Logged BEFORE the first subagent call for a task.
```json
{"event":"task_started","ts":"<ISO-8601>","task_id":"<id>","attempt":<N>}
```

### task_completed
Logged after task reaches "done" status.
```json
{"event":"task_completed","ts":"<ISO-8601>","task_id":"<id>","status":"done","commit_msg":"<msg>"}
```

### task_failed
Logged after FlightCheck returns NO-GO.
```json
{"event":"task_failed","ts":"<ISO-8601>","task_id":"<id>","attempt":<N>,"failure":"<summary>"}
```

### task_scrubbed
Logged when a task is scrubbed (aborted by crew decision).
```json
{"event":"task_scrubbed","ts":"<ISO-8601>","task_id":"<id>","reason":"<crew_decision|split>"}
```

### step_entered
Logged BEFORE each subagent invocation.
```json
{"event":"step_entered","ts":"<ISO-8601>","task_id":"<id>","step":"<boost|quality_gate|flight_check>","agent":"<agent-name>"}
```

### step_completed
Logged AFTER each subagent returns.
```json
{"event":"step_completed","ts":"<ISO-8601>","task_id":"<id>","step":"<name>","result":"<summary>"}
```

### user_input_requested
Logged when Houston halts to await crew input (3+ failures).
```json
{"event":"user_input_requested","ts":"<ISO-8601>","task_id":"<id>","reason":"<3+ failures>"}
```

### user_input_received
Logged when the user responds to a crew consultation.
```json
{"event":"user_input_received","ts":"<ISO-8601>","task_id":"<id>","action":"<new_vector|split|adjust_criteria|abort>","guidance":"<text>"}
```

## CLI Usage

```bash
missionctrl log task_started --task-id task-1 --manifest manifest.json
missionctrl log step_entered --task-id task-1 --data '{"step":"boost","agent":"Booster-subagent"}'
missionctrl log task_completed --task-id task-1 --data '{"commit_msg":"feat: add auth"}'
```
