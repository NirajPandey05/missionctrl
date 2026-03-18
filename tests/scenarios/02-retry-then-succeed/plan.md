# Flight Plan: Parse Config File

## Mission Brief
Implement a config file parser that reads TOML format.

## Recon Findings
No existing config parser found.

## Architecture Decisions
Use Python's tomllib (stdlib in 3.11+).

## Phases

### Phase 1: Config Parser
**Objective:** Implement TOML config file parser
**Target files:** src/config.py, tests/test_config.py
**Depends on:** nothing

**Deliverables:**
- load_config(path) reads TOML file and returns dict
- Error handling for missing files and invalid TOML

**Acceptance Criteria:**
- [ ] File src/config.py exists
- [ ] load_config() returns a dict with "database.host" key when given valid TOML
- [ ] load_config() raises FileNotFoundError for missing files
- [ ] load_config() raises ValueError for invalid TOML syntax
- [ ] Running pytest tests/test_config.py passes with 0 failures

**Burn estimate:** Medium
