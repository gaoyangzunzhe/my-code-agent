from __future__ import annotations

import json

from harness.tools.base import tool

from harness.memory import query_memory_entries, write_memory
from harness.schema.memory_schema import LoadMemoryInputSchema, WriteMemoryInputSchema
from harness.protocol.tools import build_tool_payload


@tool(args_schema=LoadMemoryInputSchema)
def load_memory_tool(
    memory_name: str | None = None,
    scope: str = "auto",
    memory_type: str = "all",
) -> str:
    """按名称加载完整记忆，或按 scope/type 列出记忆摘要。"""
    result = query_memory_entries(memory_name, scope, memory_type)
    return build_tool_payload("load_memory", result)


@tool(args_schema=WriteMemoryInputSchema)
def write_memory_tool(
    name: str,
    type: str,
    description: str,
    body: str,
    scope: str,
) -> str:
    """显式写入一条记忆，内部会自动去重和合并。"""
    result = write_memory(name, type, description, body, scope)  # type: ignore[arg-type]
    return build_tool_payload("write_memory", result)
