# Scenario 01: Happy Path

Two-task mission where both tasks succeed on the first attempt.

## Manual Verification Steps

1. Run `missionctrl init plan.md --output-dir /tmp/01-happy-path`
2. Verify output matches `expected-manifest.json` structure (task count, IDs, criteria)
3. Run `missionctrl validate --manifest /tmp/01-happy-path/manifest.json` → expect PASS
4. Run `missionctrl levels --manifest /tmp/01-happy-path/manifest.json` → task-1 at Level 0, task-2 at Level 1
5. Simulate execution:
   ```bash
   missionctrl transition task-1 in-progress --manifest /tmp/01-happy-path/manifest.json
   missionctrl transition task-1 review --manifest /tmp/01-happy-path/manifest.json
   missionctrl transition task-1 verification --manifest /tmp/01-happy-path/manifest.json
   missionctrl transition task-1 done --manifest /tmp/01-happy-path/manifest.json
   missionctrl status --manifest /tmp/01-happy-path/manifest.json
   ```
6. Verify task-1 is "done" and task-2 is still "pending"
7. Complete task-2 the same way

## Expected Outcome
- Both tasks reach "done" status
- `missionctrl status` shows 2 done, 0 failed
- mission-log.jsonl contains task_started and task_completed events for both tasks
