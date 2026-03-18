"""Tests for state_machine.py — every valid transition passes, every invalid raises."""
import sys, os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import pytest
from lib.state_machine import validate, InvalidTransitionError, VALID_TRANSITIONS


def test_all_valid_transitions():
    """Every entry in VALID_TRANSITIONS should pass validate()."""
    for from_status, to_list in VALID_TRANSITIONS.items():
        for to_status in to_list:
            validate(from_status, to_status)  # Must not raise


def test_invalid_transitions():
    """Common invalid transitions must raise InvalidTransitionError."""
    invalid = [
        ("pending", "done"),
        ("pending", "review"),
        ("pending", "failed"),
        ("in-progress", "pending"),
        ("in-progress", "done"),
        ("in-progress", "failed"),
        ("review", "in-progress"),
        ("review", "done"),
        ("verification", "in-progress"),
        ("done", "in-progress"),
        ("done", "failed"),
        ("scrubbed", "pending"),
    ]
    for from_s, to_s in invalid:
        with pytest.raises(InvalidTransitionError):
            validate(from_s, to_s)


def test_unknown_from_status():
    with pytest.raises(InvalidTransitionError, match="Unknown status"):
        validate("nonexistent", "pending")


def test_valid_retry_path():
    """failed -> in-progress is a valid retry."""
    validate("failed", "in-progress")


def test_valid_escalation_path():
    """failed -> awaiting-user-input is valid."""
    validate("failed", "awaiting-user-input")


def test_valid_resume_path():
    """awaiting-user-input -> in-progress is valid."""
    validate("awaiting-user-input", "in-progress")


def test_valid_scrub_path():
    """awaiting-user-input -> scrubbed is valid."""
    validate("awaiting-user-input", "scrubbed")
