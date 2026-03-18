# Scenario 03: Crash Recovery

Mission crashed mid-task-2 (boost step started, never completed). Tests that `missionctrl recover` correctly identifies the resume point.

## Pre-conditions
- `pre-crash-manifest.json`: task-1 done, task-2 in-progress
- `pre-crash-log.jsonl`: task-2 boost step entered but never completed

## Manual Verification Steps

1. Copy pre-crash files:
   ```bash
   cp pre-crash-manifest.json /tmp/03-crash/manifest.json
   cp pre-crash-log.jsonl /tmp/03-crash/mission-log.jsonl
   ```

2. Run recovery:
   ```bash
   missionctrl recover --manifest /tmp/03-crash/manifest.json \
                       --log /tmp/03-crash/mission-log.jsonl
   ```

3. Expected output:
   ```
   Recovery state:
     Completed tasks:   ['task-1']
     In-progress task:  task-2
     Awaiting input:    (none)
     Interrupted step:  boost on task-2

   No inconsistencies detected.
   ```

4. Resume from task-2 (re-enter at boost step):
   ```bash
   missionctrl log mission_resumed --data '{"resume_point":"task-2"}'
   missionctrl transition task-2 review --manifest /tmp/03-crash/manifest.json
   missionctrl transition task-2 verification --manifest /tmp/03-crash/manifest.json
   missionctrl transition task-2 done --manifest /tmp/03-crash/manifest.json
   ```

## Expected Outcome
- Recovery correctly identifies task-2 as interrupted at boost step
- task-1 is correctly identified as completed (not re-run)
- Mission can resume from task-2 without data loss
