from __future__ import annotations

import json
import os
from typing import Any, Iterable

from dotenv import load_dotenv
from openai import OpenAI

from harness.protocol.messages import (
    AIMessage,
    AIMessageChunk,
    BaseMessage,
    to_openai_messages,
)
from harness.tools.base import Tool


class LLMClient:
    """openai SDK 直连的 LLM 客户端适配器(替代 langchain ChatOpenAI)。

    - `bind_tools(tools)` 返回带工具绑定的新实例(agent_loop / subagent 用)
    - `invoke(messages)` 非流式调用(memory / subagent 用)
    - `stream(messages)` 流式调用(agent_loop 主循环用)
    响应统一转换为自研消息类型,与序列化/派发契约一致。
    """

    def __init__(
        self,
        client: OpenAI,
        model: str,
        *,
        temperature: int = 0,
        tools: list[Tool] | None = None,
    ) -> None:
        self._client = client
        self._model = model
        self._temperature = temperature
        self._tools = tools or []

    def bind_tools(self, tools: Iterable[Tool]) -> "LLMClient":
        return LLMClient(
            client=self._client,
            model=self._model,
            temperature=self._temperature,
            tools=list(tools),
        )

    def _create(self, messages: list[BaseMessage], *, stream: bool) -> Any:
        kwargs: dict[str, Any] = {
            "model": self._model,
            "messages": to_openai_messages(messages),
            "temperature": self._temperature,
        }
        if self._tools:
            kwargs["tools"] = [t.to_openai_spec() for t in self._tools]
        if stream:
            kwargs["stream"] = True
        return self._client.chat.completions.create(**kwargs)

    def invoke(self, messages: list[BaseMessage]) -> AIMessage:
        response = self._create(messages, stream=False)
        return _parse_openai_message(response.choices[0].message)

    def stream(self, messages: list[BaseMessage]) -> Iterable[AIMessageChunk]:
        response_stream = self._create(messages, stream=True)
        for chunk in response_stream:
            yield _parse_openai_chunk(chunk)


def _parse_openai_message(message: Any) -> AIMessage:
    """openai 非流式 message → AIMessage(规范化 tool_calls)。"""
    content = message.content or ""
    tool_calls: list[dict[str, Any]] = []
    if message.tool_calls:
        for tc in message.tool_calls:
            arguments = tc.function.arguments or "{}"
            try:
                args = json.loads(arguments)
            except json.JSONDecodeError:
                args = {}
            tool_calls.append(
                {
                    "id": tc.id,
                    "name": tc.function.name,
                    "args": args,
                    "type": "tool_call",
                }
            )
    return AIMessage(content=content, tool_calls=tool_calls)


def _parse_openai_chunk(chunk: Any) -> AIMessageChunk:
    """openai 流式 chunk → AIMessageChunk(增量,含 tool_call 片段累加器)。"""
    if not chunk.choices:
        return AIMessageChunk(content="")
    delta = chunk.choices[0].delta
    content = delta.content or ""
    tool_calls: list[dict[str, Any]] = []
    if delta.tool_calls:
        for tc in delta.tool_calls:
            function = tc.function
            tool_calls.append(
                {
                    "index": tc.index,
                    "id": tc.id,
                    "name": function.name if function else None,
                    "arguments": function.arguments if function else "",
                }
            )
    return AIMessageChunk(content=content, tool_calls=tool_calls)


def load_llm() -> LLMClient:
    load_dotenv()

    api_key = os.getenv("API_KEY")
    base_url = os.getenv("BASE_URL")
    model = os.getenv("MODEL")

    if not api_key:
        raise ValueError("Missing API_KEY in environment.")
    if not model:
        raise ValueError("Missing MODEL in environment.")

    client = OpenAI(api_key=api_key, base_url=base_url)
    return LLMClient(client=client, model=model, temperature=0)


def create_client_from_config(model_config: "ModelConfig") -> LLMClient:
    """按 ModelConfig 创建模型客户端；未显式提供的字段沿用环境变量。"""

    from harness.config.settings import ModelConfig

    assert isinstance(model_config, ModelConfig)

    load_dotenv()

    api_key = model_config.api_key or os.getenv("API_KEY")
    base_url = model_config.base_url or os.getenv("BASE_URL")
    model = model_config.model or os.getenv("MODEL")

    if not api_key:
        raise ValueError("Missing API_KEY in environment.")
    if not model:
        raise ValueError("Missing MODEL in environment.")

    client = OpenAI(api_key=api_key, base_url=base_url)
    return LLMClient(client=client, model=model, temperature=model_config.temperature)
