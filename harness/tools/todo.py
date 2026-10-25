from __future__ import annotations

import json
from typing import Any

from harness.tools.base import tool
from pydantic import BaseModel, Field

from harness.protocol.tools import build_tool_error, build_tool_success
from harness.protocol.events import emit_event
from harness.runtime.context import get_runtime_context


ALLOWED_TODO_STATUS = {"pending", "in_progress", "complete"}


class TodoWriteInput(BaseModel):
    todos: list[dict[str, str]] = Field(
        ...,
        description=(
            "完整 todo 列表。列表每个元素必须是单键字典，key 是描述，value 是状态。"
            "状态只能是 pending、in_progress、complete。"
        ),
    )


def validate_todo_list(todos: Any) -> tuple[bool, str | None]:
    if not isinstance(todos, list):
        return False, "todo_list_must_be_list"

    for item in todos:
        if not isinstance(item, dict):
            return False, "todo_item_must_be_dict"
        if len(item) != 1:
            return False, "todo_item_must_have_single_pair"

        description, status = next(iter(item.items()))
        if not isinstance(description, str) or not description.strip():
            return False, "todo_description_must_be_non_empty_string"
        if not isinstance(status, str) or status not in ALLOWED_TODO_STATUS:
            return False, "invalid_todo_status"

    return True, None


def _normalize_todos(todos: list[dict[str, str]]) -> list[dict[str, str]]:
    return [
        {str(description): str(status)}
        for item in todos
        for description, status in item.items()
    ]


def todo_write(todos: list[dict[str, str]]) -> list[dict[str, str]]:
    is_valid, error_code = validate_todo_list(todos)
    if not is_valid:
        raise ValueError(error_code or "invalid_todo_list")

    normalized = _normalize_todos(todos)
    context = get_runtime_context()
    context.todo_state.items = [dict(item) for item in normalized]
    emit_event(
        "tasks_changed",
        payload={"change": "todo_write", "todos": [dict(item) for item in normalized]},
    )
    return [dict(item) for item in normalized]


def get_todo_list() -> list[dict[str, str]]:
    return [dict(item) for item in get_runtime_context().todo_state.items]


@tool(args_schema=TodoWriteInput)
def todo_write_tool(todos: list[dict[str, str]]) -> str:
    """写入并更新当前内存中的 todo 列表，多步任务应主动创建并持续更新它。"""
    try:
        updated_todos = todo_write(todos)
    except ValueError as exc:
        return build_tool_error("todo_write", str(exc))

    return build_tool_success(
        "todo_write",
        todos=updated_todos,
        count=len(updated_todos),
    )
