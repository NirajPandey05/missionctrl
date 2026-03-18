"""Parse FlightPlan agent's plan.md output into a list of task dicts."""

import re
from typing import List, Dict, Any


# Regex patterns matching FlightPlan.agent.md output format
_PHASE_HEADER = re.compile(r"^###\s+Phase\s+(\d+):\s+(.+)$", re.MULTILINE)
_ACCEPTANCE_CRITERION = re.compile(r"^\s*-\s+\[\s*\]\s+(.+)$", re.MULTILINE)
_TARGET_FILES = re.compile(r"\*\*Target files?:\*\*\s*(.+)$", re.MULTILINE)
_DEPENDS_ON = re.compile(r"\*\*Depends on:\*\*\s*(.+)$", re.MULTILINE)
_OBJECTIVE = re.compile(r"\*\*Objective:\*\*\s*(.+)$", re.MULTILINE)
_BURN_ESTIMATE = re.compile(r"\*\*Burn estimate:\*\*\s*(.+)$", re.MULTILINE)
_MISSION_TITLE = re.compile(r"^#\s+Flight Plan:\s*(.+)$", re.MULTILINE)


def _parse_depends_on(raw: str) -> List[str]:
    """Parse depends_on string into a list of task IDs."""
    raw = raw.strip()
    if raw.lower() in ("nothing", "none", "—", "-", ""):
        return []
    # Could be "Phase 1", "task-1, task-2", etc.
    parts = re.split(r"[,;]\s*", raw)
    result = []
    for p in parts:
        p = p.strip()
        if not p or p.lower() in ("nothing", "none"):
            continue
        # Normalize "Phase N" → "task-N"
        m = re.match(r"[Pp]hase\s+(\d+)", p)
        if m:
            result.append(f"task-{m.group(1)}")
        else:
            result.append(p)
    return result


def parse_plan(md_text: str, plan_source: str = "plan.md") -> List[Dict[str, Any]]:
    """Parse plan.md text into a list of task dicts ready for manifest.json.

    Each task dict has:
        id, title, description, phase, status, depends_on,
        acceptance_criteria, assigned_agent, attempt_count,
        verification_result, user_guidance, failure_log, history
    """
    # Split into phase sections
    phase_matches = list(_PHASE_HEADER.finditer(md_text))
    if not phase_matches:
        return []

    tasks = []
    for i, match in enumerate(phase_matches):
        phase_num = int(match.group(1))
        phase_title = match.group(2).strip()

        # Extract text for this phase section
        start = match.start()
        end = phase_matches[i + 1].start() if i + 1 < len(phase_matches) else len(md_text)
        section = md_text[start:end]

        # Extract fields
        objective_m = _OBJECTIVE.search(section)
        description = objective_m.group(1).strip() if objective_m else phase_title

        criteria = [c.strip() for c in _ACCEPTANCE_CRITERION.findall(section)]
        # Ensure minimum 2 criteria
        if len(criteria) < 2:
            criteria += [f"[MANUAL] Phase {phase_num} implementation complete"] * (2 - len(criteria))

        target_m = _TARGET_FILES.search(section)
        target_files = target_m.group(1).strip() if target_m else ""

        depends_m = _DEPENDS_ON.search(section)
        depends_on = _parse_depends_on(depends_m.group(1)) if depends_m else []

        # Determine assigned agent (frontend vs backend heuristic)
        title_lower = phase_title.lower()
        is_frontend = any(w in title_lower for w in ("ui", "frontend", "component", "view", "page", "style", "css", "react", "vue", "svelte"))
        assigned_agent = "Payload-subagent" if is_frontend else "Booster-subagent"

        task = {
            "id": f"task-{phase_num}",
            "title": phase_title,
            "description": description + (f" Target files: {target_files}" if target_files else ""),
            "phase": phase_num,
            "status": "pending",
            "depends_on": depends_on,
            "acceptance_criteria": criteria,
            "assigned_agent": assigned_agent,
            "attempt_count": 0,
            "verification_result": None,
            "user_guidance": None,
            "failure_log": [],
            "history": [],
        }
        tasks.append(task)

    return tasks


def extract_mission_title(md_text: str) -> str:
    """Extract mission title from plan.md header."""
    m = _MISSION_TITLE.search(md_text)
    return m.group(1).strip() if m else "Unnamed Mission"
