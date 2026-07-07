from __future__ import annotations

from typing import Any

from memory import ensure_memory_directories
from task.task_store import ensure_task_database
from utils.cecurity import set_working_directory, set_workspace_root


def initialize_agent_runtime(payload: dict[str, Any]) -> None:
    workspace_dir = payload.get("workspace_dir")
    if workspace_dir is not None:
        set_workspace_root(workspace_dir)

    working_directory = payload.get("working_directory")
    if working_directory is not None:
        set_working_directory(working_directory)

    ensure_task_database()
    ensure_memory_directories()
