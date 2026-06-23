from __future__ import annotations

from typing import Any, Callable

from utils.cli_style import print_color_prefix


def apply_context_compact(
    payload: dict[str, Any],
    compact_name: str,
    compact_func: Callable[[dict[str, Any]], dict[str, Any]],
) -> dict[str, Any]:
    messages = payload.get("messages")
    compacted_payload = compact_func(payload)

    if not isinstance(messages, list):
        return compacted_payload

    compacted_messages = compacted_payload.get("messages")
    if not isinstance(compacted_messages, list):
        return payload

    if compacted_messages != messages:
        messages[:] = compacted_messages
        print_color_prefix("agent> ", "cyan", f"已执行上下文压缩: {compact_name}")

    return payload
