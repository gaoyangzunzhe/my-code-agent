from __future__ import annotations

import json
import re
import threading
from typing import Any
from xml.sax.saxutils import escape

from harness.protocol.events import emit_event
from harness.protocol.messages import HumanMessage, ToolMessage
from harness.runtime.dispatcher import execute_tool_output
from harness.runtime.context import clone_runtime_context, get_runtime_context, set_runtime_context

COMMAND_TOOL_NAME = "run_command_tool"
BACKGROUND_RESULT_PREVIEW_CHARS = 200

SLOW_COMMAND_PATTERNS = [
    r"\bpip\s+install\b",
    r"\bpython\s+-m\s+pip\s+install\b",
    r"\bnpm\s+(install|ci|update|rebuild)\b",
    r"\bpnpm\s+(install|add|update)\b",
    r"\byarn\s+(install|add|upgrade)\b",
    r"\bcargo\s+(build|check|test)\b",
    r"\bgo\s+build\b",
    r"\bmake\b",
    r"\bcmake\b",
    r"\btsc\b",
    r"\bnpm\s+run\s+build\b",
    r"\bpnpm\s+build\b",
    r"\byarn\s+build\b",
]


def is_slow_tool_call(tool_name: str, tool_args: dict[str, Any]) -> bool:
    if tool_name != COMMAND_TOOL_NAME:
        return False

    command = str(tool_args.get("command", "")).strip().lower()
    if not command:
        return False

    return any(re.search(pattern, command) for pattern in SLOW_COMMAND_PATTERNS)


def should_run_in_background(tool_call: dict[str, Any]) -> bool:
    tool_args = tool_call.get("args", {})
    if bool(tool_args.get("run_in_background")):
        return True

    return is_slow_tool_call(tool_call.get("name", ""), tool_args)


def _get_manager() -> "BackgroundTaskManager":
    context = get_runtime_context()
    manager = context.background_manager
    if manager is None:
        manager = BackgroundTaskManager()
        context.background_manager = manager
    return manager


class BackgroundTaskManager:
    """一个 Agent 实例持有的后台任务状态；不再使用模块级全局字典。"""

    def __init__(self) -> None:
        self._counter = 0
        self._tasks: dict[int, dict[str, str]] = {}
        self._results: dict[int, str] = {}
        self._lock = threading.Lock()

    def create_task(self, tool_call: dict[str, Any], tool_map: dict[str, Any]) -> int:
        tool_name = tool_call["name"]
        tool_args = tool_call.get("args", {})
        command = str(tool_args.get("command") or tool_name)

        with self._lock:
            self._counter += 1
            bg_id = self._counter
            self._tasks[bg_id] = {
                "tool_use_id": str(tool_call["id"]),
                "command": command,
                "status": "running",
            }
        runtime_context = clone_runtime_context()

        def worker() -> None:
            set_runtime_context(clone_runtime_context(runtime_context))
            result = execute_tool_output(tool_call, tool_map)
            with self._lock:
                if bg_id in self._tasks:
                    self._tasks[bg_id]["status"] = "completed"
                self._results[bg_id] = result
            emit_event(
                "background_task_completed",
                payload={"task_id": bg_id, "tool_name": tool_name, "command": command},
            )

        thread = threading.Thread(target=worker, daemon=True)
        thread.start()
        return bg_id

    def collect_completed(self) -> list[str]:
        with self._lock:
            completed_ids = [
                bg_id
                for bg_id, task_info in self._tasks.items()
                if task_info.get("status") == "completed"
            ]

        notifications: list[str] = []
        for bg_id in completed_ids:
            with self._lock:
                task_info = self._tasks.pop(bg_id, None)
                result = self._results.pop(bg_id, "")

            if task_info is None:
                continue

            preview = escape(result[:BACKGROUND_RESULT_PREVIEW_CHARS])
            command = escape(task_info.get("command", ""))
            tool_use_id = escape(task_info.get("tool_use_id", ""))
            status = escape(task_info.get("status", "completed"))
            notification = (
                "<task_notification>"
                f"<id>{bg_id}</id>"
                f"<tool_use_id>{tool_use_id}</tool_use_id>"
                f"<command>{command}</command>"
                f"<status>{status}</status>"
                f"<result_preview>{preview}</result_preview>"
                "</task_notification>"
            )
            notifications.append(notification)

        return notifications


def create_background_task(tool_call: dict[str, Any], tool_map: dict[str, Any]) -> int:
    bg_id = _get_manager().create_task(tool_call, tool_map)
    emit_event(
        "background_task_started",
        payload={
            "task_id": bg_id,
            "tool_name": tool_call.get("name", ""),
            "command": str(tool_call.get("args", {}).get("command") or tool_call.get("name", "")),
        },
    )
    return bg_id


def build_background_placeholder_tool_message(tool_call: dict[str, Any], bg_id: int) -> ToolMessage:
    return ToolMessage(
        content=json.dumps(
            {
                "ok": True,
                "background_task_id": bg_id,
                "status": "running",
                "message": "后台任务已启动，结果稍后通知。",
            },
            ensure_ascii=False,
        ),
        tool_call_id=tool_call["id"],
        name=tool_call["name"],
    )


def collect_completed_background_tasks() -> list[str]:
    return _get_manager().collect_completed()


def build_background_notification_message(notifications: list[str]) -> HumanMessage | None:
    if not notifications:
        return None

    return HumanMessage(content="后台任务通知:\n" + "\n".join(notifications))
