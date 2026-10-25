from __future__ import annotations

import json
from typing import Any

from harness.hooks.manager import run_after_tool_hooks, run_before_tool_hooks
from harness.protocol.events import emit_event
from harness.protocol.messages import ToolMessage
from harness.security import format_display_path


def _build_tool_log_message(tool_name: str, tool_args: dict[str, Any]) -> str:
    file_path = tool_args.get("file_path")
    if not isinstance(file_path, str) or not file_path.strip():
        return f"正在执行工具: {tool_name}"

    try:
        display_path = format_display_path(file_path)
    except Exception:
        display_path = file_path

    return f"正在执行工具: {tool_name} ({display_path})"


def _tool_display_path(tool_args: dict[str, Any]) -> str | None:
    file_path = tool_args.get("file_path")
    if not isinstance(file_path, str) or not file_path.strip():
        return None
    try:
        return format_display_path(file_path)
    except Exception:
        return file_path


def execute_tool_call(tool_call: dict[str, Any], tool_map: dict[str, Any]) -> ToolMessage:
    return ToolMessage(
        content=execute_tool_output(tool_call, tool_map),
        tool_call_id=tool_call["id"],
        name=tool_call["name"],
    )


def execute_tool_output(
    tool_call: dict[str, Any],
    tool_map: dict[str, Any],
) -> str:
    tool_name = tool_call["name"]
    tool_args = tool_call.get("args", {})
    tool = tool_map.get(tool_name)

    emit_event(
        "tool_started",
        payload={
            "tool_call_id": str(tool_call.get("id", "")),
            "tool_name": tool_name,
            "display_path": _tool_display_path(tool_args),
            "message": _build_tool_log_message(tool_name, tool_args),
        },
    )

    is_allowed, blocked_output = run_before_tool_hooks(tool_name, tool_args)
    if not is_allowed:
        final_output = blocked_output or '{"ok": false, "error": "permission_denied"}'
        return run_after_tool_hooks(tool_name, tool_args, final_output)

    if tool is None:
        tool_output = json.dumps(
            {
                "ok": False,
                "error": "tool_not_found",
                "tool_name": tool_name,
            },
            ensure_ascii=False,
        )
    else:
        try:
            tool_output = tool.invoke(tool_args)
        except Exception as exc:  # pragma: no cover
            tool_output = json.dumps(
                {
                    "ok": False,
                    "error": "tool_execution_failed",
                    "tool_name": tool_name,
                    "message": str(exc),
                },
                ensure_ascii=False,
            )

    final_output = run_after_tool_hooks(tool_name, tool_args, tool_output)
    emit_event(
        "tool_finished",
        payload=_build_tool_finished_payload(tool_call, final_output),
    )
    return final_output


def _build_tool_finished_payload(
    tool_call: dict[str, Any], tool_output: str
) -> dict[str, Any]:
    payload: dict[str, Any] = {
        "tool_call_id": str(tool_call.get("id", "")),
        "tool_name": tool_call.get("name", ""),
    }
    try:
        result = json.loads(tool_output)
    except (TypeError, ValueError):
        return payload

    if isinstance(result, dict):
        payload["ok"] = bool(result.get("ok"))
        payload["action"] = result.get("action")
        payload["error"] = result.get("error")
    return payload
