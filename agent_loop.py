from __future__ import annotations

from typing import Any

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
from utils.agent_launch import apply_launch_config, build_launch_config, parse_launch_args
from utils.agent_runtime import execute_tool_call
from utils.agent_init import initialize_agent_runtime
from utils.cli_input import prompt_input
from utils.cli_style import print_color_prefix
from utils.llm import load_llm
from utils.message_utils import (
    ensure_system_message,
    extract_text_content,
    normalize_messages,
    serialize_message,
)

MAX_AGENT_STEPS = 100


def agent_loop(payload: dict[str, Any]) -> dict[str, Any]:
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

        response = bound_llm.invoke(messages)
        messages.append(response)

        if not response.tool_calls:
            return {
                "ok": True,
                "reply": extract_text_content(response.content),
                "steps": step,
                "messages": [serialize_message(message) for message in messages],
            }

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

    return {
        "ok": False,
        "error": "max_agent_steps_exceeded",
        "steps": MAX_AGENT_STEPS,
        "messages": [serialize_message(message) for message in messages],
    }


def main() -> None:
    args = parse_launch_args()
    launch_config = build_launch_config(args)
    initialize_agent_runtime(launch_config)
    messages: list[dict[str, str]] = []
    print_color_prefix(
        "agent> ", "cyan", "输入你的要求，回车发送，输入 exit 或 空行 结束。"
    )

    while True:
        user_input = prompt_input("user> ", "cyan").strip()
        if not user_input:
            run_before_exit_hooks(messages)
            break
        if user_input.lower() in {"exit", "quit"}:
            run_before_exit_hooks(messages)
            break

        messages.append({"role": "user", "content": user_input})
        payload: dict[str, Any] = apply_launch_config({"messages": messages}, launch_config)

        result = agent_loop(payload)
        reply = result.get("reply", "")
        print(f"assistant> {reply}")
        messages = result.get("messages", messages)


if __name__ == "__main__":
    main()
