from __future__ import annotations

from typing import Any

from harness.memory import ensure_memory_directories
from harness.tasks.store import ensure_task_database
from harness.security import set_working_directory, set_workspace_root
from harness.runtime.context import get_runtime_context


def ensure_runtime_context() -> None:
    # 运行上下文由 Agent.run / 调用方注入（携带 dispatcher、确认处理器等服务）。
    # 这里绝不替换上下文，只保证存在一个上下文实例。
    get_runtime_context()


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
