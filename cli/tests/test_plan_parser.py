"""Tests for plan_parser.py — sample plan.md -> expected task list."""
import sys, os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import pytest
from lib.plan_parser import parse_plan, extract_mission_title

SAMPLE_PLAN = """
# Flight Plan: Add User Authentication

## Mission Brief
Add JWT-based authentication to the API.

## Recon Findings
Existing routes in src/routes/. No auth middleware yet.

## Architecture Decisions
Use jsonwebtoken library.

## Phases

### Phase 1: Database Schema
**Objective:** Create users table with password hashing
**Target files:** migrations/001_users.sql, src/models/User.py
**Depends on:** nothing

**Deliverables:**
- Create migration file
- Create User model with bcrypt password hashing

**Acceptance Criteria:**
- [ ] File migrations/001_users.sql exists
- [ ] Running pytest tests/test_user_model.py passes with 0 failures
- [ ] User.create() raises ValueError on empty password

**Burn estimate:** Medium

---

### Phase 2: Auth Endpoints
**Objective:** Implement /login and /register endpoints
**Target files:** src/routes/auth.py, tests/test_auth.py
**Depends on:** Phase 1

**Deliverables:**
- POST /register creates user
- POST /login returns JWT token

**Acceptance Criteria:**
- [ ] POST /register returns 201 with user ID
- [ ] POST /login returns 200 with JWT token
- [ ] POST /login with wrong password returns 401

**Burn estimate:** High
"""


def test_parse_two_phases():
    tasks = parse_plan(SAMPLE_PLAN)
    assert len(tasks) == 2


def test_task_ids():
    tasks = parse_plan(SAMPLE_PLAN)
    assert tasks[0]["id"] == "task-1"
    assert tasks[1]["id"] == "task-2"


def test_task_titles():
    tasks = parse_plan(SAMPLE_PLAN)
    assert tasks[0]["title"] == "Database Schema"
    assert tasks[1]["title"] == "Auth Endpoints"


def test_acceptance_criteria_count():
    tasks = parse_plan(SAMPLE_PLAN)
    assert len(tasks[0]["acceptance_criteria"]) == 3
    assert len(tasks[1]["acceptance_criteria"]) == 3


def test_depends_on():
    tasks = parse_plan(SAMPLE_PLAN)
    assert tasks[0]["depends_on"] == []
    assert tasks[1]["depends_on"] == ["task-1"]


def test_initial_status():
    tasks = parse_plan(SAMPLE_PLAN)
    for t in tasks:
        assert t["status"] == "pending"
        assert t["attempt_count"] == 0
        assert t["failure_log"] == []


def test_extract_mission_title():
    title = extract_mission_title(SAMPLE_PLAN)
    assert title == "Add User Authentication"


def test_empty_plan():
    tasks = parse_plan("")
    assert tasks == []


def test_minimum_criteria_padding():
    """A phase with only 1 criterion should be padded to 2."""
    plan = """
### Phase 1: Single Criterion Phase
**Objective:** Test
**Depends on:** nothing

**Acceptance Criteria:**
- [ ] File exists

**Burn estimate:** Low
"""
    tasks = parse_plan(plan)
    assert len(tasks[0]["acceptance_criteria"]) == 2
