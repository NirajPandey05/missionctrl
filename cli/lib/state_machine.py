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
