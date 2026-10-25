from __future__ import annotations

import json
from pathlib import Path
from typing import Any
from uuid import uuid4


TOOL_OUTPUT_DIR_NAME = "tool_output"
SINGLE_TOOL_RESULT_THRESHOLD = 2_000
LAST_TOOL_BATCH_TOTAL_THRESHOLD = 8_000
TOOL_RESULT_PREVIEW_CHARS = 2_000


def _get_tool_output_dir() -> Path:
    from harness.runtime.context import get_runtime_context

    context = get_runtime_context()
    if context.data_dir is not None:
        base_dir = context.data_dir / "tool-output" / context.run_id
    else:
        base_dir = Path(__file__).resolve().parent.parent.parent / TOOL_OUTPUT_DIR_NAME
    base_dir.mkdir(parents=True, exist_ok=True)
    return base_dir


def _build_tool_output_file_name(message: dict[str, Any]) -> str:
    tool_name = str(message.get("name") or "tool").strip() or "tool"
    tool_call_id = str(message.get("tool_call_id") or uuid4().hex).strip() or uuid4().hex
    safe_tool_name = "".join(character if character.isalnum() or character in {"_", "-"} else "_" for character in tool_name)
    safe_tool_call_id = "".join(
        character if character.isalnum() or character in {"_", "-"} else "_"
        for character in tool_call_id
    )
    return f"{safe_tool_name}_{safe_tool_call_id}.txt"


def _get_message_content_length(message: dict[str, Any]) -> int:
    content = message.get("content")
    if not isinstance(content, str):
        return 0
    return len(content)


def compact_tool_result_message(
    message: dict[str, Any],
    threshold: int = SINGLE_TOOL_RESULT_THRESHOLD,
) -> dict[str, Any]:
    content = message.get("content")
    if not isinstance(content, str):
        return message

    if len(content) <= threshold:
        return message

    output_file_path = _get_tool_output_dir() / _build_tool_output_file_name(message)
    output_file_path.write_text(content, encoding="utf-8")

    compacted_message = dict(message)
    preview_content = content[:TOOL_RESULT_PREVIEW_CHARS]
    compacted_message["content"] = (
        f"{preview_content}\n\n"
        f"[Tool result truncated. Only the first {TOOL_RESULT_PREVIEW_CHARS} characters are shown here. "
        f"Full content saved at: {output_file_path}]"
    )
    return compacted_message


def compact_last_tool_batch(
    payload: dict[str, Any],
    threshold: int = LAST_TOOL_BATCH_TOTAL_THRESHOLD,
) -> dict[str, Any]:
    messages = payload.get("messages")
    if not isinstance(messages, list) or not messages:
        return payload

    last_message = messages[-1]
    if not isinstance(last_message, dict) or last_message.get("role") != "tool":
        return payload

    batch_indexes: list[int] = []
    for index in range(len(messages) - 1, -1, -1):
        message = messages[index]
        if not isinstance(message, dict):
            break
        if message.get("role") != "tool":
            break
        batch_indexes.append(index)

    batch_indexes.reverse()
    compacted_messages = [dict(message) if isinstance(message, dict) else message for message in messages]

    def get_batch_total_length() -> int:
        return sum(
            _get_message_content_length(compacted_messages[index])
            for index in batch_indexes
            if isinstance(compacted_messages[index], dict)
        )

    if get_batch_total_length() <= threshold:
        return payload

    sorted_indexes = sorted(
        batch_indexes,
        key=lambda index: _get_message_content_length(compacted_messages[index]),
        reverse=True,
    )

    for index in sorted_indexes:
        if get_batch_total_length() <= threshold:
            break

        message = compacted_messages[index]
        if not isinstance(message, dict):
            continue

        compacted_messages[index] = compact_tool_result_message(message)

    updated_payload = dict(payload)
    updated_payload["messages"] = compacted_messages
    return updated_payload
