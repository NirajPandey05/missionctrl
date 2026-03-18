# Flight Plan: User Registration

## Mission Brief
Add user registration with email validation.

## Recon Findings
Existing User model at src/models/user.py.

## Architecture Decisions
Validate email with regex before saving.

## Phases

### Phase 1: Email Validation
**Objective:** Add email validation to User model
**Target files:** src/models/user.py, tests/test_user.py
**Depends on:** nothing

**Deliverables:**
- validate_email() method raises ValueError on invalid email

**Acceptance Criteria:**
- [ ] validate_email("bad") raises ValueError
- [ ] validate_email("user@example.com") returns True
- [ ] Running pytest tests/test_user.py passes with 0 failures

**Burn estimate:** Low

---

### Phase 2: Registration Endpoint
**Objective:** POST /register endpoint with email validation
**Target files:** src/routes/auth.py, tests/test_auth.py
**Depends on:** Phase 1

**Deliverables:**
- POST /register validates email and returns 201 or 422

**Acceptance Criteria:**
- [ ] POST /register with valid email returns 201
- [ ] POST /register with invalid email returns 422
- [ ] Running pytest tests/test_auth.py passes with 0 failures

**Burn estimate:** Medium
