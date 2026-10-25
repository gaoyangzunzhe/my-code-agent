from __future__ import annotations

from typing import Any

from harness.protocol.messages import (
    AIMessage,
    BaseMessage,
    HumanMessage,
    SystemMessage,
    ToolMessage,
)


def normalize_messages(
    payload: dict[str, Any],
    *,
    default_system_prompt: str | None = None,
) -> list[BaseMessage]:
    if "messages" in payload:
        messages: list[BaseMessage] = []
        for item in payload["messages"]:
            role = item.get("role")
            content = item.get("content", "")
            if role == "system":
                messages.append(SystemMessage(content=content))
            elif role == "assistant":
                tool_calls = item.get("tool_calls")
                if tool_calls:
                    messages.append(AIMessage(content=content, tool_calls=tool_calls))
                else:
                    messages.append(AIMessage(content=content))
            elif role == "tool":
                messages.append(
                    ToolMessage(
                        content=content,
                        tool_call_id=str(item.get("tool_call_id", "")),
                        name=item.get("name"),
                    )
                )
            else:
                messages.append(HumanMessage(content=content))
        return messages

    prompt = payload.get("prompt") or payload.get("input")
    if not prompt:
        raise ValueError("payload must contain 'messages' or 'prompt'.")

    if default_system_prompt is None:
        raise ValueError("payload with 'prompt' requires 'system_prompt' or default_system_prompt.")

    return [
        SystemMessage(content=payload.get("system_prompt", default_system_prompt)),
        HumanMessage(content=prompt),
    ]


def ensure_system_message(
    messages: list[BaseMessage],
    *,
    system_prompt: str | None = None,
) -> list[BaseMessage]:
    if messages and isinstance(messages[0], SystemMessage):
        return messages
    if system_prompt is None:
        raise ValueError("system_prompt is required to build a system message.")
    return [SystemMessage(content=system_prompt), *messages]


def extract_text_content(content: Any) -> str:
    if isinstance(content, str):
        return content

    if isinstance(content, list):
        text_parts: list[str] = []
        for item in content:
            if isinstance(item, dict) and item.get("type") == "text":
                text_parts.append(item.get("text", ""))
        return "\n".join(part for part in text_parts if part).strip()

    return str(content)


def serialize_message(message: BaseMessage) -> dict[str, Any]:
    role = "assistant"
    if isinstance(message, SystemMessage):
        role = "system"
    elif isinstance(message, HumanMessage):
        role = "user"
    elif isinstance(message, ToolMessage):
        role = "tool"

    data: dict[str, Any] = {
        "role": role,
        "content": extract_text_content(message.content),
    }

    tool_calls = getattr(message, "tool_calls", None)
    if tool_calls:
        data["tool_calls"] = tool_calls

    if isinstance(message, ToolMessage):
        data["name"] = message.name
        data["tool_call_id"] = message.tool_call_id

    return data
