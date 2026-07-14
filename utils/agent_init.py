from __future__ import annotations

from typing import Any

from memory import ensure_memory_directories
from task.task_store import ensure_task_database
from utils.cecurity import set_working_directory, set_workspace_root
from utils.runtime_context import (
    create_runtime_context,
    get_runtime_context,
    set_runtime_context,
)


def ensure_runtime_context() -> None:
    runtime_context = get_runtime_context()
    if runtime_context.workspace_root is None:
        set_runtime_context(create_runtime_context())


def initialize_agent_runtime(payload: dict[str, Any]) -> None:
    ensure_runtime_context()

    workspace_dir = payload.get("workspace_dir")
    if workspace_dir is not None:
        set_workspace_root(workspace_dir)

    working_directory = payload.get("working_directory")
    if working_directory is not None:
        set_working_directory(working_directory)

    ensure_task_database()
    ensure_memory_directories()
