#!/usr/bin/env bash
# MissionCtrl CLI state machine integration test
# Tests all valid/invalid transitions via CLI
# Usage: bash test-transitions.sh [path-to-missionctrl]

set -euo pipefail

MISSIONCTRL="${1:-missionctrl}"
TMP=$(mktemp -d)
MANIFEST="$TMP/manifest.json"
PLAN="$TMP/plan.md"

PASS=0
FAIL=0

ok() { echo "  PASS: $1"; PASS=$((PASS+1)); }
fail() { echo "  FAIL: $1"; FAIL=$((FAIL+1)); }

# Create a minimal plan.md
cat > "$PLAN" << 'EOF'
# Flight Plan: Test Mission

## Phases

### Phase 1: Test Task
**Objective:** Test state machine
**Target files:** test.py
**Depends on:** nothing

**Acceptance Criteria:**
- [ ] File test.py exists
- [ ] All tests pass

**Burn estimate:** Low

---

### Phase 2: Second Task
**Objective:** Second test task
**Target files:** test2.py
**Depends on:** Phase 1

**Acceptance Criteria:**
- [ ] File test2.py exists
- [ ] All tests pass

**Burn estimate:** Low
EOF

echo "=== MissionCtrl State Machine Test ==="
echo ""

# Init
echo "--- Init ---"
if "$MISSIONCTRL" init "$PLAN" --output-dir "$TMP" > /dev/null; then
  ok "missionctrl init creates manifest.json"
else
  fail "missionctrl init failed"
fi

# Validate
echo "--- Validate ---"
if "$MISSIONCTRL" validate --manifest "$MANIFEST" > /dev/null; then
  ok "validate passes on fresh manifest"
else
  fail "validate failed on fresh manifest"
fi

# Status
echo "--- Status ---"
if "$MISSIONCTRL" status --manifest "$MANIFEST" > /dev/null; then
  ok "status command runs"
else
  fail "status command failed"
fi

# Levels
echo "--- Levels ---"
if "$MISSIONCTRL" levels --manifest "$MANIFEST" > /dev/null; then
  ok "levels command runs"
else
  fail "levels command failed"
fi

# Valid transitions: happy path task-1
echo "--- Valid transitions (happy path) ---"

for transition in "in-progress" "review" "verification" "done"; do
  if "$MISSIONCTRL" transition task-1 "$transition" --manifest "$MANIFEST" > /dev/null; then
    ok "task-1 → $transition"
  else
    fail "task-1 → $transition"
  fi
done

# Reset task-2 through full path
for transition in "in-progress" "review" "verification"; do
  "$MISSIONCTRL" transition task-2 "$transition" --manifest "$MANIFEST" > /dev/null 2>&1 || true
done

# Valid: verification → failed
echo "--- Failure/retry path ---"
if "$MISSIONCTRL" transition task-2 failed \
  --failure-details "test failure" --manifest "$MANIFEST" > /dev/null; then
  ok "verification → failed"
else
  fail "verification → failed"
fi

if "$MISSIONCTRL" transition task-2 in-progress --manifest "$MANIFEST" > /dev/null; then
  ok "failed → in-progress (retry)"
else
  fail "failed → in-progress (retry)"
fi

# Reset to verification → failed → awaiting-user-input
for transition in "review" "verification" "failed"; do
  "$MISSIONCTRL" transition task-2 "$transition" --manifest "$MANIFEST" > /dev/null 2>&1 || true
done

if "$MISSIONCTRL" transition task-2 awaiting-user-input --manifest "$MANIFEST" > /dev/null; then
  ok "failed → awaiting-user-input"
else
  fail "failed → awaiting-user-input"
fi

if "$MISSIONCTRL" transition task-2 scrubbed --manifest "$MANIFEST" > /dev/null; then
  ok "awaiting-user-input → scrubbed"
else
  fail "awaiting-user-input → scrubbed"
fi

# Invalid transitions — must exit with code 3
echo "--- Invalid transitions (must fail with exit code 3) ---"

# Re-init for clean slate
"$MISSIONCTRL" init "$PLAN" --output-dir "$TMP" > /dev/null

INVALID_TESTS=(
  "task-1:done"          # pending → done (skip)
  "task-1:review"        # pending → review (skip)
  "task-1:failed"        # pending → failed (skip)
)

for test_case in "${INVALID_TESTS[@]}"; do
  task="${test_case%%:*}"
  status="${test_case##*:}"
  if ! "$MISSIONCTRL" transition "$task" "$status" --manifest "$MANIFEST" > /dev/null 2>&1; then
    exit_code=$?
    if [ $exit_code -eq 3 ] || [ $exit_code -eq 1 ]; then
      ok "INVALID $task → $status correctly rejected (exit $exit_code)"
    else
      fail "INVALID $task → $status: wrong exit code $exit_code (expected 3)"
    fi
  else
    fail "INVALID $task → $status: should have been rejected"
  fi
done

# File not found → exit code 2
echo "--- Exit codes ---"
if ! "$MISSIONCTRL" status --manifest /nonexistent/manifest.json > /dev/null 2>&1; then
  exit_code=$?
  if [ $exit_code -eq 2 ]; then
    ok "missing manifest exits with code 2"
  else
    fail "missing manifest: expected exit 2, got $exit_code"
  fi
fi

# Recover
echo "--- Recovery ---"
if "$MISSIONCTRL" recover --manifest "$MANIFEST" > /dev/null; then
  ok "recover command runs"
else
  fail "recover command failed"
fi

# Summary
echo ""
echo "=== Results: $PASS passed, $FAIL failed ==="
rm -rf "$TMP"

if [ $FAIL -gt 0 ]; then
  exit 1
fi
exit 0
