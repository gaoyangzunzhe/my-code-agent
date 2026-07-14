from __future__ import annotations

import json

from langchain_core.tools import tool

from protocol.tool_protocol import build_tool_error, build_tool_success
from schema.task_schema import CreateTaskInputSchema, TaskIdInputSchema
from task.task_store import (
    claim_task,
    complete_task,
    create_task,
    delete_task,
    get_task,
    get_task_list_lines,
    list_tasks,
    print_task_list,
)


@tool(args_schema=CreateTaskInputSchema)
def create_task_tool(subject: str, description: str, blockedBy: list[int]) -> str:
    """创建一个新 task，初始状态为 pending。"""
    try:
        task = create_task(subject, description, blockedBy)
    except ValueError as exc:
        return build_tool_error("create_task", str(exc))

    return build_tool_success(
        "create_task",
        task=task.model_dump(),
    )


@tool
def list_tasks_tool() -> str:
    """列出所有 task。"""
    tasks = list_tasks()
    if not tasks:
        return build_tool_success(
            "list_tasks",
            count=0,
            message="no_tasks",
            empty=True,
            tasks=[],
        )

    print_task_list(tasks)
    return build_tool_success(
        "list_tasks",
        count=len(tasks),
        empty=False,
        tasks=[task.model_dump() for task in tasks],
        lines=get_task_list_lines(tasks),
    )


@tool(args_schema=TaskIdInputSchema)
def get_task_tool(task_id: int) -> str:
    """根据 id 获取 task 详细信息。"""
    try:
        task = get_task(task_id)
    except ValueError as exc:
        return build_tool_error("get_task", str(exc), task_id=task_id)

    return build_tool_success(
        "get_task",
        task_id=task_id,
        task=task.model_dump(),
    )


@tool(args_schema=TaskIdInputSchema)
def claim_task_tool(task_id: int) -> str:
    """认领一个 pending task，并把状态更新为 in_progress。"""
    try:
        task = claim_task(task_id)
    except ValueError as exc:
        return build_tool_error("claim_task", str(exc), task_id=task_id)

    return build_tool_success(
        "claim_task",
        task_id=task_id,
        task=task.model_dump(),
    )


@tool(args_schema=TaskIdInputSchema)
def complete_task_tool(task_id: int) -> str:
    """完成一个 in_progress task，并尝试找出被解锁的 pending task。"""
    try:
        result = complete_task(task_id)
    except ValueError as exc:
        return build_tool_error("complete_task", str(exc), task_id=task_id)

    return build_tool_success(
        "complete_task",
        task_id=task_id,
        completed_task=result["completed_task"],
        unblocked_tasks=result["unblocked_tasks"],
        message=result["message"],
    )


@tool(args_schema=TaskIdInputSchema)
def delete_task_tool(task_id: int) -> str:
    """删除一个 complete 状态的 task。"""
    try:
        task = delete_task(task_id)
    except ValueError as exc:
        return build_tool_error("delete_task", str(exc), task_id=task_id)

    return build_tool_success(
        "delete_task",
        task_id=task_id,
        deleted_task=task.model_dump(),
        message=f"deleted_task #{task.id} {task.subject}",
    )
