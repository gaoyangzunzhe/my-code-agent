from __future__ import annotations

from collections.abc import Iterable
from typing import Any

from harness.protocol.events import emit_event
from harness.protocol.messages import (
    AIMessage,
    AIMessageChunk,
    BaseMessage,
    message_chunk_to_message,
)


def _iter_text_parts(content: Any) -> Iterable[str]:
    if isinstance(content, str):
        if content:
            yield content
        return

    if isinstance(content, list):
        for item in content:
            if isinstance(item, dict) and item.get("type") == "text":
                text = item.get("text", "")
                if text:
                    yield text


def stream_llm_response(
    bound_llm: Any,
    messages: list[BaseMessage],
    *,
    step: int | None = None,
) -> AIMessage:
    """聚合流式 chunk 为最终 AIMessage；文本增量通过事件发布，不写终端。"""

    combined_chunk: AIMessageChunk | None = None
    has_text = False

    for chunk in bound_llm.stream(messages):
        if not isinstance(chunk, AIMessageChunk):
            continue

        combined_chunk = chunk if combined_chunk is None else combined_chunk + chunk

        text_parts = list(_iter_text_parts(chunk.content))
        if not text_parts:
            continue

        if not has_text:
            has_text = True
            emit_event("assistant_message_started", step=step)

        for text in text_parts:
            emit_event("assistant_text_delta", step=step, payload={"text": text})

    if has_text:
        emit_event("assistant_message_completed", step=step)

    if combined_chunk is None:
        return AIMessage(content="")

    return message_chunk_to_message(combined_chunk)
