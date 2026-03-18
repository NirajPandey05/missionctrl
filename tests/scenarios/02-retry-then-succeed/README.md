# Scenario 02: Retry Then Succeed

Single task that fails on attempt 1 (missing error handling), then succeeds on attempt 2.

## Manual Verification Steps

1. Run `missionctrl init plan.md --output-dir /tmp/02-retry`
2. Simulate failure on attempt 1:
   ```bash
   missionctrl transition task-1 in-progress --manifest /tmp/02-retry/manifest.json
   missionctrl transition task-1 review --manifest /tmp/02-retry/manifest.json
   missionctrl transition task-1 verification --manifest /tmp/02-retry/manifest.json
   missionctrl transition task-1 failed \
     --failure-details "load_config() raises AttributeError instead of ValueError on invalid TOML" \
     --manifest /tmp/02-retry/manifest.json
   ```
3. Verify attempt_count is now 1 in manifest.json
4. Verify failure_log has one entry
5. Simulate retry and success:
   ```bash
   missionctrl transition task-1 in-progress --manifest /tmp/02-retry/manifest.json
   missionctrl transition task-1 review --manifest /tmp/02-retry/manifest.json
   missionctrl transition task-1 verification --manifest /tmp/02-retry/manifest.json
   missionctrl transition task-1 done --manifest /tmp/02-retry/manifest.json
   ```
6. Verify task-1 is "done" with attempt_count=2

## Expected Outcome
- Task completes with attempt_count = 2
- failure_log has 1 entry from attempt 1
- History shows full transition path: pending → in-progress → review → verification → failed → in-progress → review → verification → done
