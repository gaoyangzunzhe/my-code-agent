from __future__ import annotations

from typing import Any


SNIP_MESSAGE_THRESHOLD = 12
HEAD_MESSAGE_COUNT = 3
TAIL_MESSAGE_COUNT = 3


def _find_tool_group_end(messages: list[dict[str, Any]], index: int) -> int:
    """返回 assistant 消息 `index` 的 tool 结果组的排他结束下标。

    如果该 assistant 有 tool_calls 但后面没有紧跟 tool 消息（异常历史），
    返回超出列表长度的值，把它当作"不可被压缩切开"的处理。
    """
    message = messages[index]
    if message.get("role") != "assistant" or not message.get("tool_calls"):
        return index + 1

    end = index + 1
    while end < len(messages) and messages[end].get("role") == "tool":
        end += 1
    if end == index + 1:
        return len(messages) + 1
    return end


def _is_clean_boundary(messages: list[dict[str, Any]], boundary: int) -> bool:
    """边界 `boundary` 是否"干净"：保留前缀 [0, boundary) 与其后缀都自成一体。

    判定：不存在某个在边界之前（含边界内）的 assistant 消息，它的 tool 结果
    跨过了边界。这样无论从哪个方向看，assistant 的 tool_calls 与对应的
    tool 结果都不会被压缩拆散。
    """
    for index, message in enumerate(messages):
        if message.get("role") != "assistant" or not message.get("tool_calls"):
            continue
        if index < boundary < _find_tool_group_end(messages, index):
            return False
    return True


def _find_clean_boundaries(messages: list[dict[str, Any]]) -> list[int]:
    return [
        boundary
        for boundary in range(len(messages) + 1)
        if _is_clean_boundary(messages, boundary)
    ]


def _choose_head_boundary(messages: list[dict[str, Any]], boundaries: list[int], head_limit: int) -> int:
    """选择保留前缀的右边界：尽量贴近 head_limit，但必须干净。

    若 head_limit 本身不干净（说明头部的 assistant 结果延续到了更后面），
    向右扩展到第一个干净边界，把这些结果一并保留，而不是把它们拆掉。
    """
    for boundary in boundaries:
        if boundary >= head_limit:
            return boundary
    return head_limit


def _choose_tail_boundary(messages: list[dict[str, Any]], boundaries: list[int], tail_limit: int) -> int:
    """选择保留后缀的左边界：尽量大（多删），但不能越过 tail_limit，且必须干净。"""
    candidates = [boundary for boundary in boundaries if boundary <= tail_limit]
    if not candidates:
        return tail_limit
    return max(candidates)


def snip_compact(payload: dict[str, Any], threshold: int = SNIP_MESSAGE_THRESHOLD) -> dict[str, Any]:
    messages = payload.get("messages")
    if not isinstance(messages, list):
        return payload

    if len(messages) < threshold:
        return payload

    total = len(messages)
    preserved_message_count = HEAD_MESSAGE_COUNT + TAIL_MESSAGE_COUNT
    if total <= preserved_message_count:
        return payload

    boundaries = _find_clean_boundaries(messages)

    head_limit = HEAD_MESSAGE_COUNT
    tail_limit = total - TAIL_MESSAGE_COUNT

    head_boundary = _choose_head_boundary(messages, boundaries, head_limit)
    tail_boundary = _choose_tail_boundary(messages, boundaries, tail_limit)

    if tail_boundary <= head_boundary:
        return payload

    compacted_messages = [
        *messages[:head_boundary],
        {
            "role": "user",
            "content": f"中间已有 {tail_boundary - head_boundary} 条消息被 snip 省略，请结合前后上下文继续处理。",
        },
        *messages[tail_boundary:],
    ]

    updated_payload = dict(payload)
    updated_payload["messages"] = compacted_messages
    return updated_payload
