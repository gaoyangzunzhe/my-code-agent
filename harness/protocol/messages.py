from __future__ import annotations

import json
from dataclasses import dataclass, field
from typing import Any


@dataclass
class BaseMessage:
    """所有消息的基类:统一持有内容槽位。"""

    content: str = ""


@dataclass
class SystemMessage(BaseMessage):
    """系统角色消息。"""


@dataclass
class HumanMessage(BaseMessage):
    """用户角色消息。"""


@dataclass
class AIMessage(BaseMessage):
    """助手角色消息。

    tool_calls 为规范化格式(与序列化/派发契约一致):
    [{"id": str, "name": str, "args": dict, "type": "tool_call"}]
    """

    tool_calls: list[dict[str, Any]] = field(default_factory=list)


@dataclass
class ToolMessage(BaseMessage):
    """工具执行结果消息,携带 tool_call_id 回填到对应的工具调用。"""

    tool_call_id: str = ""
    name: str | None = None


@dataclass
class AIMessageChunk(AIMessage):
    """流式增量消息。

    流式期间 tool_calls 是累加器而非规范化 dict:
    [{"index": int, "id": str | None, "name": str | None, "arguments": str}]
    `__add__` 负责把相邻 chunk 合并成完整消息(替代 langchain 的 chunk 加法)。
    """

    tool_calls: list[dict[str, Any]] = field(default_factory=list)

    def __add__(self, other: "AIMessageChunk") -> "AIMessageChunk":
        if not isinstance(other, AIMessageChunk):
            return NotImplemented
        return _merge_chunks(self, other)


def _merge_chunks(left: AIMessageChunk, right: AIMessageChunk) -> AIMessageChunk:
    return AIMessageChunk(
        content=(left.content or "") + (right.content or ""),
        tool_calls=_merge_tool_call_deltas(left.tool_calls, right.tool_calls),
    )


def _merge_tool_call_deltas(
    left: list[dict[str, Any]], right: list[dict[str, Any]]
) -> list[dict[str, Any]]:
    """按 OpenAI 的 index 合并 tool_call 增量片段。

    id/name 只在每个 tool_call 的首片段出现,后续片段只携带 arguments 增量;
    arguments 是 JSON 字符串,跨片段直接拼接,最终在 message_chunk_to_message 统一解析。
    """
    merged = [dict(delta) for delta in left]
    for delta in right:
        index = delta.get("index", len(merged))
        match = next((acc for acc in merged if acc.get("index") == index), None)
        if match is None:
            merged.append(dict(delta))
            continue
        match["arguments"] = (match.get("arguments") or "") + (delta.get("arguments") or "")
        if delta.get("id"):
            match["id"] = delta["id"]
        if delta.get("name"):
            match["name"] = delta["name"]
    return merged


def message_chunk_to_message(chunk: AIMessageChunk) -> AIMessage:
    """把累加完成的 chunk 转换为完整 AIMessage(替代 langchain 的 message_chunk_to_message)。"""
    tool_calls: list[dict[str, Any]] = []
    for acc in chunk.tool_calls:
        arguments = (acc.get("arguments") or "").strip()
        try:
            args = json.loads(arguments) if arguments else {}
        except json.JSONDecodeError:
            args = {}
        tool_calls.append(
            {
                "id": acc.get("id"),
                "name": acc.get("name"),
                "args": args,
                "type": "tool_call",
            }
        )
    return AIMessage(content=chunk.content or "", tool_calls=tool_calls)


def _content_to_str(content: Any) -> str:
    """把 str 或多段内容块列表规整为纯文本。"""
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        parts = [
            str(item.get("text", ""))
            for item in content
            if isinstance(item, dict) and item.get("type") == "text"
        ]
        return "\n".join(p for p in parts if p).strip()
    return str(content)


def _to_openai_message(message: BaseMessage) -> dict[str, Any]:
    """单条消息 → OpenAI chat 线格式。"""
    if isinstance(message, ToolMessage):
        wire: dict[str, Any] = {
            "role": "tool",
            "tool_call_id": message.tool_call_id,
            "content": _content_to_str(message.content),
        }
        if message.name:
            wire["name"] = message.name
        return wire
    if isinstance(message, SystemMessage):
        return {"role": "system", "content": _content_to_str(message.content)}
    if isinstance(message, HumanMessage):
        return {"role": "user", "content": _content_to_str(message.content)}

    # AIMessage(含 AIMessageChunk,但 chunk 在进入这里前已被 message_chunk_to_message 转换)
    wire = {"role": "assistant", "content": _content_to_str(message.content)}
    if message.tool_calls:
        wire["tool_calls"] = [
            {
                "id": tc["id"],
                "type": "function",
                "function": {
                    "name": tc["name"],
                    "arguments": json.dumps(tc.get("args", {}), ensure_ascii=False),
                },
            }
            for tc in message.tool_calls
        ]
    return wire


def to_openai_messages(messages: list[BaseMessage]) -> list[dict[str, Any]]:
    """消息列表 → OpenAI chat 线格式列表。"""
    return [_to_openai_message(message) for message in messages]
