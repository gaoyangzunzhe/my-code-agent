from __future__ import annotations

from typing import Any

TOOL_CALL_COUNT_THRESHOLD = 10
RECENT_TOOL_RESULT_COUNT = 3
TOOL_RESULT_MAX_CHARS = 120
COMPACTED_TOOL_RESULT_TEXT = "Earlier tool result compacted. Re-run if needed."


def count_tool_call_info(messages: list[dict[str, Any]]) -> int:
    tool_call_count = 0

    for message in messages:
        tool_calls = message.get("tool_calls")
        if isinstance(tool_calls, list):
            tool_call_count += len(tool_calls)

    return tool_call_count


def micro_compact(
    payload: dict[str, Any], threshold: int = TOOL_CALL_COUNT_THRESHOLD
) -> dict[str, Any]:
    messages = payload.get("messages")
    if not isinstance(messages, list):
        return payload

    if count_tool_call_info(messages) <= threshold:
        return payload

    compacted_messages = [dict(message) for message in messages]
    tool_message_indexes = [
        index
        for index, message in enumerate(compacted_messages)
        if message.get("role") == "tool" and isinstance(message.get("content"), str)
    ]

    if len(tool_message_indexes) <= RECENT_TOOL_RESULT_COUNT:
        return payload

    preserved_indexes = set(tool_message_indexes[-RECENT_TOOL_RESULT_COUNT:])

    for index in tool_message_indexes:
        if index in preserved_indexes:
            continue

        message = compacted_messages[index]
        content = message["content"]
        if len(content) > TOOL_RESULT_MAX_CHARS:
            message["content"] = COMPACTED_TOOL_RESULT_TEXT

    updated_payload = dict(payload)
    updated_payload["messages"] = compacted_messages
    return updated_payload
