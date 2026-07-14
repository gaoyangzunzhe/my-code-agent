from __future__ import annotations

from typing import Any

from langchain_core.messages import HumanMessage

from background_task import (
    build_background_notification_message,
    build_background_placeholder_tool_message,
    collect_completed_background_tasks,
    create_background_task,
    should_run_in_background,
)
from context_compact import (
    apply_context_compact,
    compact_last_tool_batch,
    micro_compact,
    snip_compact,
)
from hooks import run_before_exit_hooks, run_before_llm_hooks
from tools import get_registered_tools
from utils.agent_init import initialize_agent_runtime
from utils.agent_launch import apply_launch_config, build_launch_config, parse_launch_args
from utils.agent_runtime import execute_tool_call
from utils.cecurity import reset_dangerous_command_retry_state
from utils.cli_input import prompt_input
from utils.cli_style import print_color_prefix
from utils.llm import load_llm
from utils.message_utils import (
    ensure_system_message,
    extract_text_content,
    normalize_messages,
    serialize_message,
)
from utils.runtime_context import reset_runtime_context
from utils.stream import stream_llm_response

MAX_AGENT_STEPS = 100


def agent_loop(payload: dict[str, Any]) -> dict[str, Any]:
    reset_runtime_context()
    reset_dangerous_command_retry_state()

    payload = apply_context_compact(payload, "snip_compact", snip_compact)
    payload = apply_context_compact(payload, "micro_compact", micro_compact)
    payload = apply_context_compact(
        payload, "compact_last_tool_batch", compact_last_tool_batch
    )

    initialize_agent_runtime(payload)

    is_allowed, blocked_message = run_before_llm_hooks(payload)
    if not is_allowed:
        return {
            "ok": False,
            "error": "before_llm_hook_blocked",
            "message": blocked_message,
            "messages": payload.get("messages", []),
        }

    llm = load_llm()
    tools = get_registered_tools()
    tool_map = {tool.name: tool for tool in tools}
    bound_llm = llm.bind_tools(tools)
    messages = ensure_system_message(normalize_messages(payload))

    for step in range(1, MAX_AGENT_STEPS + 1):
        notifications = collect_completed_background_tasks()
        notification_message = build_background_notification_message(notifications)
        if notification_message is not None:
            messages.append(notification_message)

        response = stream_llm_response(bound_llm, messages)
        messages.append(response)

        if not response.tool_calls:
            validation_payload = {
                "messages": [serialize_message(message) for message in messages]
            }
            is_allowed, blocked_message = run_before_llm_hooks(validation_payload)
            if not is_allowed and blocked_message:
                messages.append(HumanMessage(content=blocked_message))
                continue

            result = {
                "ok": True,
                "reply": extract_text_content(response.content),
                "steps": step,
                "messages": [serialize_message(message) for message in messages],
            }
            run_before_exit_hooks(result["messages"])
            return result

        for tool_call in response.tool_calls:
            if should_run_in_background(tool_call):
                bg_id = create_background_task(tool_call, tool_map, "agent> ")
                messages.append(
                    build_background_placeholder_tool_message(tool_call, bg_id)
                )
            else:
                messages.append(execute_tool_call(tool_call, tool_map))

        notifications = collect_completed_background_tasks()
        notification_message = build_background_notification_message(notifications)
        if notification_message is not None:
            messages.append(notification_message)

    result = {
        "ok": False,
        "error": "max_agent_steps_exceeded",
        "steps": MAX_AGENT_STEPS,
        "messages": [serialize_message(message) for message in messages],
    }
    run_before_exit_hooks(result["messages"])
    return result


def main() -> None:
    args = parse_launch_args()
    launch_config = build_launch_config(args)
    initialize_agent_runtime(launch_config)

    messages: list[dict[str, str]] = []
    print_color_prefix(
        "agent> ",
        "cyan",
        "输入你的要求。单行可直接回车发送，多行可粘贴后按 Ctrl+J 发送，输入 exit 或空行结束。",
    )

    while True:
        raw_user_input = prompt_input("user> ", "cyan")
        normalized_user_input = raw_user_input.strip()
        if not normalized_user_input:
            break
        if normalized_user_input.lower() in {"exit", "quit"}:
            break

        user_input = raw_user_input.rstrip("\r\n")
        messages.append({"role": "user", "content": user_input})
        payload: dict[str, Any] = apply_launch_config(
            {"messages": messages}, launch_config
        )

        result = agent_loop(payload)
        messages = result.get("messages", messages)


if __name__ == "__main__":
    main()
