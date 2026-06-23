from __future__ import annotations

import json
from typing import Any

from langchain_core.tools import tool
from pydantic import BaseModel, Field

from utils.cli_style import cyan_text, green_text, yellow_text


ALLOWED_TODO_STATUS = {"pending", "in_progress", "complete"}
_todo_items: list[dict[str, str]] = []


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


def _render_todo_line(description: str, status: str) -> str:
    if status == "pending":
        return f"[ ] {description}"
    if status == "in_progress":
        return cyan_text(f"[▸] {description}")
    return green_text(f"[✓] {description}")


def _print_todo_list(todos: list[dict[str, str]]) -> None:
    print(yellow_text("当前todo列表"))
    if not todos:
        print(yellow_text("(空)"))
        return

    for item in todos:
        description, status = next(iter(item.items()))
        print(_render_todo_line(description, status))


def todo_write(todos: list[dict[str, str]]) -> list[dict[str, str]]:
    global _todo_items

    is_valid, error_code = validate_todo_list(todos)
    if not is_valid:
        raise ValueError(error_code or "invalid_todo_list")

    _todo_items = [{str(description): str(status)} for item in todos for description, status in item.items()]
    _print_todo_list(_todo_items)
    return [dict(item) for item in _todo_items]


def get_todo_list() -> list[dict[str, str]]:
    return [dict(item) for item in _todo_items]


@tool(args_schema=TodoWriteInput)
def todo_write_tool(todos: list[dict[str, str]]) -> str:
    """写入并更新当前内存中的 todo 列表，多步任务应主动创建并持续更新它。"""
    try:
        updated_todos = todo_write(todos)
    except ValueError as exc:
        return json.dumps(
            {
                "ok": False,
                "error": str(exc),
            },
            ensure_ascii=False,
        )

    return json.dumps(
        {
            "ok": True,
            "todos": updated_todos,
            "count": len(updated_todos),
        },
        ensure_ascii=False,
    )
