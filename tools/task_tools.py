from __future__ import annotations

import json

from langchain_core.tools import tool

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
            "task": task.model_dump(),
        },
        ensure_ascii=False,
    )


@tool
def list_tasks_tool() -> str:
    """列出所有 task。"""
    tasks = list_tasks()
    if not tasks:
        return json.dumps(
            {
                "ok": True,
                "count": 0,
                "message": "no_tasks",
                "tasks": [],
            },
            ensure_ascii=False,
        )

    print_task_list(tasks)
    return json.dumps(
        {
            "ok": True,
            "count": len(tasks),
            "tasks": [task.model_dump() for task in tasks],
            "lines": get_task_list_lines(tasks),
        },
        ensure_ascii=False,
    )


@tool(args_schema=TaskIdInputSchema)
def get_task_tool(task_id: int) -> str:
    """根据 id 获取 task 详细信息。"""
    try:
        task = get_task(task_id)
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
            "task": task.model_dump(),
        },
        ensure_ascii=False,
    )


@tool(args_schema=TaskIdInputSchema)
def claim_task_tool(task_id: int) -> str:
    """认领一个 pending task，并把状态更新为 in_progress。"""
    try:
        task = claim_task(task_id)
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
            "task": task.model_dump(),
        },
        ensure_ascii=False,
    )


@tool(args_schema=TaskIdInputSchema)
def complete_task_tool(task_id: int) -> str:
    """完成一个 in_progress task，并尝试找出被解锁的 pending task。"""
    try:
        result = complete_task(task_id)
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
            "completed_task": result["completed_task"],
            "unblocked_tasks": result["unblocked_tasks"],
            "message": result["message"],
        },
        ensure_ascii=False,
    )


@tool(args_schema=TaskIdInputSchema)
def delete_task_tool(task_id: int) -> str:
    """删除一个 complete 状态的 task。"""
    try:
        task = delete_task(task_id)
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
            "deleted_task": task.model_dump(),
            "message": f"deleted_task #{task.id} {task.subject}",
        },
        ensure_ascii=False,
    )
