"""State machine for MissionCtrl task lifecycle."""

VALID_TRANSITIONS = {
    "pending":             ["in-progress"],
    "in-progress":         ["review"],
    "review":              ["verification"],
    "verification":        ["done", "failed"],
    "failed":              ["in-progress", "awaiting-user-input"],
    "awaiting-user-input": ["in-progress", "scrubbed"],
}

ALL_STATUSES = set(VALID_TRANSITIONS.keys()) | {"done", "scrubbed"}


class InvalidTransitionError(Exception):
    """Raised when a state transition is not allowed."""
    pass


TERMINAL_STATUSES = {"done", "scrubbed"}


def validate(from_status: str, to_status: str) -> None:
    """Validate a state transition. Raises InvalidTransitionError if invalid."""
    if from_status not in VALID_TRANSITIONS:
        if from_status in TERMINAL_STATUSES:
            raise InvalidTransitionError(
                f"'{from_status}' is a terminal status — no further transitions allowed"
            )
        raise InvalidTransitionError(
            f"Unknown status '{from_status}'. Valid statuses: {sorted(ALL_STATUSES)}"
        )
    allowed = VALID_TRANSITIONS[from_status]
    if to_status not in allowed:
        raise InvalidTransitionError(
            f"Cannot transition from '{from_status}' to '{to_status}'. "
            f"Allowed: {allowed}"
        )


def get_allowed_transitions(from_status: str) -> list:
    """Return allowed next statuses from the given status."""
    return VALID_TRANSITIONS.get(from_status, [])


def verification_result_value(task: dict):
    """Normalize a task's recorded verification result to 'GO' / 'NO-GO' / None.

    Accepts the field as either a bare string ("GO") or a structured artifact
    ({"result": "GO", ...}). Returns None when nothing has been recorded.
    """
    vr = task.get("verification_result")
    if isinstance(vr, str):
        return vr.strip().upper().replace("_", "-")
    if isinstance(vr, dict):
        r = vr.get("result")
        if isinstance(r, str):
            return r.strip().upper().replace("_", "-")
    return None


def check_done_guard(task: dict) -> None:
    """Enforce that a task may only reach 'done' with a recorded FlightCheck GO.

    This is what makes verification a guarantee rather than a convention: the CLI
    refuses to mark a task done unless a GO artifact was recorded (via the `verify`
    command) during the current verification cycle. Raises InvalidTransitionError
    otherwise.
    """
    if verification_result_value(task) != "GO":
        raise InvalidTransitionError(
            "Cannot transition to 'done': no recorded FlightCheck GO for the "
            "current verification cycle. Run "
            "`missionctrl verify <task-id> --result GO` first."
        )
