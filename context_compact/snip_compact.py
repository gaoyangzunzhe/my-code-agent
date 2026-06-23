from __future__ import annotations

from typing import Any


SNIP_MESSAGE_THRESHOLD = 12
HEAD_MESSAGE_COUNT = 3
TAIL_MESSAGE_COUNT = 3


def snip_compact(payload: dict[str, Any], threshold: int = SNIP_MESSAGE_THRESHOLD) -> dict[str, Any]:
    messages = payload.get("messages")
    if not isinstance(messages, list):
        return payload

    if len(messages) < threshold:
        return payload

    preserved_message_count = HEAD_MESSAGE_COUNT + TAIL_MESSAGE_COUNT
    if len(messages) <= preserved_message_count:
        return payload

    snipped_count = len(messages) - preserved_message_count
    compacted_messages = [
        *messages[:HEAD_MESSAGE_COUNT],
        {
            "role": "user",
            "content": f"中间已有 {snipped_count} 条消息被 snip 省略，请结合前后上下文继续处理。",
        },
        *messages[-TAIL_MESSAGE_COUNT:],
    ]

    updated_payload = dict(payload)
    updated_payload["messages"] = compacted_messages
    return updated_payload
