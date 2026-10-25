from __future__ import annotations

from typing import Any

from harness.hooks.manager import run_before_exit_hooks, run_before_llm_hooks
from harness.protocol.events import emit_event
from harness.protocol.messages import BaseMessage, HumanMessage
from harness.protocol.serialization import (
    extract_text_content,
    normalize_messages,
    serialize_message,
)
from harness.context import (
    apply_context_compact,
    compact_last_tool_batch,
    micro_compact,
    snip_compact,
)
from harness.runtime.background import (
    build_background_placeholder_tool_message,
    create_background_task,
    should_run_in_background,
)
from harness.runtime.dispatcher import execute_tool_call
from harness.runtime.notifications import append_runtime_notifications
from harness.runtime.streaming import stream_llm_response
from harness.security import reset_dangerous_command_retry_state

MAX_AGENT_STEPS = 100

# 单轮内消息数量超过该值时，每一步先做一次轻量压缩，
# 防止一次长任务把上下文窗口打爆。
IN_TURN_MESSAGE_COMPACT_THRESHOLD = 40


def _apply_in_turn_compact(
    messages: list[BaseMessage],
    compact_name: str,
    compact_func: Any,
) -> list[BaseMessage]:
    serialized = [serialize_message(message) for message in messages]
    compacted_payload = compact_func({"messages": serialized})
    compacted_serialized = compacted_payload.get("messages", [])
    if compacted_serialized == serialized:
        return messages
    emit_event(
        "context_compacted",
        payload={"compact_name": compact_name, "in_turn": True},
    )
    return normalize_messages(
        {"messages": compacted_serialized}, default_system_prompt="(system)"
    )


def _compact_in_turn_messages(messages: list[BaseMessage]) -> list[BaseMessage]:
    if len(messages) < IN_TURN_MESSAGE_COMPACT_THRESHOLD:
        return messages

    messages = _apply_in_turn_compact(messages, "snip_compact", snip_compact)
    messages = _apply_in_turn_compact(messages, "micro_compact", micro_compact)
    messages = _apply_in_turn_compact(
        messages, "compact_last_tool_batch", compact_last_tool_batch
    )
    return messages


def agent_loop(payload: dict[str, Any]) -> dict[str, Any]:
    """主 agent 执行循环；由 Agent.run 在设置好运行上下文后调用。

    payload 需要包含 messages/system_prompt/workspace_dir 等初始化字段。
    """

    reset_dangerous_command_retry_state()

    payload = apply_context_compact(payload, "snip_compact", snip_compact)
    payload = apply_context_compact(payload, "micro_compact", micro_compact)
    payload = apply_context_compact(
        payload, "compact_last_tool_batch", compact_last_tool_batch
    )

    from harness.runtime.bootstrap import initialize_agent_runtime

    initialize_agent_runtime(payload)

    is_allowed, blocked_message = run_before_llm_hooks(payload)
    if not is_allowed:
        return {
            "ok": False,
            "error": "before_llm_hook_blocked",
            "message": blocked_message,
            "messages": payload.get("messages", []),
        }

    from harness.agent.prompts import build_system
    from harness.models.client import load_llm
    from harness.runtime.context import get_runtime_context
    from harness.tools.registry import get_registered_tools

    context = get_runtime_context()
    client = context.model_client or load_llm()
    tools = get_registered_tools(
        executor=context.subagent_executor,
        team_service=_team_service_adapter(),
    )
    tool_map = {tool.name: tool for tool in tools}
    bound_llm = client.bind_tools(tools)
    system_prompt = payload.get("system_prompt") or build_system()
    messages = normalize_messages(payload, default_system_prompt=system_prompt)
    from harness.protocol.serialization import ensure_system_message

    messages = ensure_system_message(messages, system_prompt=system_prompt)
    max_steps = int(payload.get("max_steps") or MAX_AGENT_STEPS)

    for step in range(1, max_steps + 1):
        messages = _compact_in_turn_messages(messages)
        append_runtime_notifications(messages)

        response = stream_llm_response(bound_llm, messages, step=step)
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
                bg_id = create_background_task(tool_call, tool_map)
                messages.append(
                    build_background_placeholder_tool_message(tool_call, bg_id)
                )
            else:
                messages.append(execute_tool_call(tool_call, tool_map))

        append_runtime_notifications(messages)

    result = {
        "ok": False,
        "error": "max_agent_steps_exceeded",
        "steps": max_steps,
        "messages": [serialize_message(message) for message in messages],
    }
    run_before_exit_hooks(result["messages"])
    return result


def _team_service_adapter() -> Any:
    from harness.agent.team import AgentTeamService
    from harness.runtime.context import get_runtime_context

    context = get_runtime_context()
    if context.team_service is not None:
        return context.team_service
    return AgentTeamService()
