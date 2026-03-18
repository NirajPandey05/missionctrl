# Flight Plan: Add Greeting Function

## Mission Brief
Add a simple greeting utility function with tests.

## Recon Findings
No existing greeting module found.

## Architecture Decisions
Pure function, no external dependencies.

## Phases

### Phase 1: Greeting Function
**Objective:** Create a greeting utility function
**Target files:** src/greeting.py, tests/test_greeting.py
**Depends on:** nothing

**Deliverables:**
- greeting(name) function that returns "Hello, <name>!"
- Unit tests covering happy path and edge cases

**Acceptance Criteria:**
- [ ] File src/greeting.py exists
- [ ] greeting("World") returns "Hello, World!"
- [ ] greeting("") raises ValueError
- [ ] Running pytest tests/test_greeting.py passes with 0 failures

**Burn estimate:** Low

---

### Phase 2: CLI Wrapper
**Objective:** Expose greeting function as a CLI command
**Target files:** src/cli.py
**Depends on:** Phase 1

**Deliverables:**
- CLI entry point that calls greeting() with a name argument
- Prints result to stdout

**Acceptance Criteria:**
- [ ] File src/cli.py exists
- [ ] python src/cli.py World outputs "Hello, World!"
- [ ] python src/cli.py with no argument exits with code 1

**Burn estimate:** Low
