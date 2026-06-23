from __future__ import annotations

import json
from typing import Any

from hooks import run_after_tool_hooks, run_before_tool_hooks
from langchain_core.messages import ToolMessage

from utils.cecurity import format_display_path
from utils.cli_style import print_color_prefix


def _build_tool_log_message(tool_name: str, tool_args: dict[str, Any]) -> str:
    file_path = tool_args.get("file_path")
    if not isinstance(file_path, str) or not file_path.strip():
        return f"正在执行工具: {tool_name}"

    try:
        display_path = format_display_path(file_path)
    except Exception:
        display_path = file_path

    return f"正在执行工具: {tool_name} ({display_path})"


def execute_tool_call(tool_call: dict[str, Any], tool_map: dict[str, Any]) -> ToolMessage:
    return execute_tool_call_with_prefix(tool_call, tool_map)


def execute_tool_output(
    tool_call: dict[str, Any],
    tool_map: dict[str, Any],
    log_prefix: str = "agent> ",
) -> str:
    tool_name = tool_call["name"]
    tool_args = tool_call.get("args", {})
    tool = tool_map.get(tool_name)

    print_color_prefix(log_prefix, "cyan", _build_tool_log_message(tool_name, tool_args))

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

    return run_after_tool_hooks(tool_name, tool_args, tool_output)


def execute_tool_call_with_prefix(
    tool_call: dict[str, Any],
    tool_map: dict[str, Any],
    log_prefix: str = "agent> ",
) -> ToolMessage:
    return ToolMessage(
        content=execute_tool_output(tool_call, tool_map, log_prefix=log_prefix),
        tool_call_id=tool_call["id"],
        name=tool_call["name"],
    )
