from __future__ import annotations

from typing import Any, Callable

from harness.protocol.events import emit_event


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
        emit_event(
            "context_compacted",
            payload={"compact_name": compact_name, "in_turn": False},
        )

    return payload
