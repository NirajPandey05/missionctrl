# Scenario 04: Crew Consultation

Task fails 3 times (flaky performance criterion). Tests the crew consultation escalation flow.

## Manual Verification Steps

1. Run `missionctrl init plan.md --output-dir /tmp/04-consultation`
2. Simulate 3 failures:
   ```bash
   for attempt in 1 2 3; do
     missionctrl transition task-1 in-progress --manifest /tmp/04-consultation/manifest.json
     missionctrl transition task-1 review --manifest /tmp/04-consultation/manifest.json
     missionctrl transition task-1 verification --manifest /tmp/04-consultation/manifest.json
     missionctrl transition task-1 failed \
       --failure-details "Performance criterion: 1200ms > 500ms threshold" \
       --manifest /tmp/04-consultation/manifest.json
   done
   ```
3. Verify attempt_count = 3 in manifest.json
4. Attempt attempt 4 — should trigger crew consultation:
   ```bash
   missionctrl transition task-1 in-progress --manifest /tmp/04-consultation/manifest.json
   missionctrl transition task-1 review --manifest /tmp/04-consultation/manifest.json
   missionctrl transition task-1 verification --manifest /tmp/04-consultation/manifest.json
   missionctrl transition task-1 failed \
     --failure-details "Still timing out at 800ms" \
     --manifest /tmp/04-consultation/manifest.json
   ```
5. Read failure_log from manifest.json — should have 4 entries
6. Escalate to awaiting-user-input:
   ```bash
   missionctrl transition task-1 awaiting-user-input --manifest /tmp/04-consultation/manifest.json
   ```
7. Simulate user providing guidance (Option 3: adjust criteria):
   ```bash
   missionctrl transition task-1 in-progress \
     --user-guidance "Change performance criterion to 2000ms threshold" \
     --manifest /tmp/04-consultation/manifest.json
   ```
8. Verify user_guidance is stored in task and attempt_count reset to 0

## Expected Outcome
- After 4+ failures, task can be escalated to awaiting-user-input
- User guidance is stored in manifest
- attempt_count resets after resuming from awaiting-user-input
