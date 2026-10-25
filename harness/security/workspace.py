from __future__ import annotations

import os
from pathlib import Path

from harness.runtime.context import get_runtime_context


WORKSPACE_ENV_NAME = "WORKSPACE_DIR"


def set_workspace_root(workspace_root: str | Path | None) -> Path:
    runtime_context = get_runtime_context()

    if workspace_root is None:
        runtime_context.workspace_root = None
        runtime_context.working_directory = None
        return get_workspace_root()

    resolved_root = Path(workspace_root).expanduser().resolve(strict=False)
    if not resolved_root.exists():
        raise ValueError("workspace_not_found")
    if not resolved_root.is_dir():
        raise ValueError("workspace_not_directory")

    runtime_context.workspace_root = resolved_root
    runtime_context.working_directory = resolved_root
    return resolved_root


def get_workspace_root() -> Path:
    runtime_context = get_runtime_context()
    if runtime_context.workspace_root is not None:
        return runtime_context.workspace_root

    configured_root = os.getenv(WORKSPACE_ENV_NAME)
    if configured_root:
        return set_workspace_root(configured_root)

    return Path.cwd().resolve()


def set_working_directory(target_path: str | Path | None) -> Path:
    runtime_context = get_runtime_context()

    if target_path is None:
        runtime_context.working_directory = get_workspace_root().resolve()
        return runtime_context.working_directory

    workspace_root = get_workspace_root().resolve()
    candidate_path = Path(target_path).expanduser()
    if not candidate_path.is_absolute():
        candidate_path = workspace_root / candidate_path

    resolved_path = candidate_path.resolve(strict=False)
    if not resolved_path.exists():
        raise ValueError("working_directory_not_found")
    if not resolved_path.is_dir():
        raise ValueError("working_directory_not_directory")

    try:
        resolved_path.relative_to(workspace_root)
    except ValueError as exc:
        raise ValueError("working_directory_outside_workspace") from exc

    runtime_context.working_directory = resolved_path
    return resolved_path


def get_working_directory() -> Path:
    runtime_context = get_runtime_context()
    if runtime_context.working_directory is not None:
        return runtime_context.working_directory

    return get_workspace_root().resolve()


def _get_working_directory_parts() -> tuple[str, ...]:
    workspace_root = get_workspace_root().resolve()
    working_directory = get_working_directory().resolve()

    try:
        relative_path = working_directory.relative_to(workspace_root)
    except ValueError:
        return ()

    return tuple(relative_path.parts)


def _resolve_relative_path(target_path: str | Path) -> Path:
    workspace_root = get_workspace_root().resolve()
    working_directory = get_working_directory().resolve()
    candidate_path = Path(target_path).expanduser()

    if candidate_path.is_absolute():
        return candidate_path.resolve(strict=False)

    working_directory_parts = _get_working_directory_parts()
    candidate_parts = candidate_path.parts
    workspace_relative_candidate = (workspace_root / candidate_path).resolve(strict=False)
    working_relative_candidate = (working_directory / candidate_path).resolve(strict=False)

    if (
        working_directory_parts
        and len(candidate_parts) >= len(working_directory_parts)
        and tuple(candidate_parts[: len(working_directory_parts)]) == working_directory_parts
    ):
        return workspace_relative_candidate

    if (
        working_directory_parts
        and candidate_parts
        and candidate_parts[0] == working_directory_parts[0]
    ):
        return workspace_relative_candidate

    if workspace_relative_candidate.exists() and not working_relative_candidate.exists():
        return workspace_relative_candidate

    return working_relative_candidate


def resolve_path(target_path: str | Path) -> Path:
    return _resolve_relative_path(target_path)


def resolve_safe_path(target_path: str) -> Path:
    workspace_root = get_workspace_root().resolve()
    resolved_path = resolve_path(target_path)

    try:
        resolved_path.relative_to(workspace_root)
    except ValueError as exc:
        raise ValueError("path_outside_workspace") from exc

    return resolved_path


def is_path_safe(target_path: str) -> bool:
    try:
        resolve_safe_path(target_path)
    except ValueError:
        return False
    return True


def is_path_in_workspace(target_path: str | Path) -> bool:
    workspace_root = get_workspace_root().resolve()
    resolved_path = resolve_path(target_path)

    try:
        resolved_path.relative_to(workspace_root)
    except ValueError:
        return False

    return True


def format_display_path(target_path: str | Path) -> str:
    workspace_root = get_workspace_root().resolve()
    resolved_path = resolve_path(target_path)

    try:
        return str(resolved_path.relative_to(workspace_root))
    except ValueError:
        return str(resolved_path)
