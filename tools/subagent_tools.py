from __future__ import annotations

import json

from langchain_core.tools import tool
from pydantic import BaseModel, Field

from subagent.spawn_subagent import spawn_subagent


class SpawnSubagentInput(BaseModel):
    description: str = Field(..., description="对子 agent 的任务描述。")


@tool(args_schema=SpawnSubagentInput)
def spawn_subagent_tool(description: str) -> str:
    """创建一个独立上下文的子 agent，让它完成局部调查或局部修改，并只返回最终摘要。"""
    summary = spawn_subagent(description)
    return json.dumps(
        {
            "ok": True,
            "summary": summary,
        },
        ensure_ascii=False,
    )
