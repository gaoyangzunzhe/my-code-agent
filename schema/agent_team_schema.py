from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field


AgentTeammateMode = Literal["read_only", "review", "implement"]


class AgentTeammateConfigSchema(BaseModel):
    name: str = Field(..., description="队友 agent 名称。")
    mode: AgentTeammateMode = Field(
        default="implement",
        description="队友 agent 执行模式。",
    )


class StartAgentTeamInputSchema(BaseModel):
    teammates: list[AgentTeammateConfigSchema] = Field(
        ...,
        min_length=1,
        description="需要启动的一组队友 agent。",
    )


class CollectAgentTeamEventsInputSchema(BaseModel):
    limit: int = Field(
        default=20,
        ge=1,
        le=200,
        description="最多收集多少条事件。",
    )
    clear: bool = Field(
        default=False,
        description="读取后是否立即清空这些事件。",
    )
