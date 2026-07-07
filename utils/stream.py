from __future__ import annotations

import sys
from collections.abc import Iterable
from typing import Any

from langchain_core.messages import AIMessage, AIMessageChunk, BaseMessage
from langchain_core.messages.utils import message_chunk_to_message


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


def _write_stream_text(text: str) -> None:
    if not text:
        return

    sys.stdout.write(text)
    sys.stdout.flush()


def stream_llm_response(
    bound_llm: Any,
    messages: list[BaseMessage],
    *,
    prefix: str = "assistant> ",
) -> AIMessage:
    combined_chunk: AIMessageChunk | None = None
    has_printed_prefix = False

    for chunk in bound_llm.stream(messages):
        if not isinstance(chunk, AIMessageChunk):
            continue

        combined_chunk = chunk if combined_chunk is None else combined_chunk + chunk

        text_parts = list(_iter_text_parts(chunk.content))
        if not text_parts:
            continue

        if not has_printed_prefix:
            sys.stdout.write(prefix)
            sys.stdout.flush()
            has_printed_prefix = True

        for text in text_parts:
            _write_stream_text(text)

    if has_printed_prefix:
        sys.stdout.write("\n")
        sys.stdout.flush()

    if combined_chunk is None:
        return AIMessage(content="")

    return message_chunk_to_message(combined_chunk)
