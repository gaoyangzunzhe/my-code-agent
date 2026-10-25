from __future__ import annotations

from pathlib import Path

from harness.security import format_display_path, resolve_path
from harness.runtime.context import ValidationState, get_runtime_context


def get_validation_state() -> ValidationState:
    return get_runtime_context().validation_state


def reset_validation_state() -> ValidationState:
    state = get_validation_state()
    state.modified_files.clear()
    state.validation_required = False
    state.validation_requested = False
    state.validation_attempted = False
    state.validation_passed = False
    return state


def mark_file_modified(file_path: str | Path) -> None:
    state = get_validation_state()
    resolved_path = resolve_path(file_path)
    state.modified_files.add(format_display_path(resolved_path))
    state.validation_required = True
    state.validation_requested = False
    state.validation_attempted = False
    state.validation_passed = False


def mark_validation_requested() -> None:
    state = get_validation_state()
    state.validation_requested = True


def mark_validation_result(passed: bool) -> None:
    state = get_validation_state()
    state.validation_attempted = True
    state.validation_requested = False
    state.validation_passed = passed
    if passed:
        state.validation_required = False


def get_modified_files() -> list[str]:
    state = get_validation_state()
    return sorted(state.modified_files)
