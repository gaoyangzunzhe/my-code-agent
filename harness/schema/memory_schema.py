from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field


MemoryType = Literal["user", "rule", "project", "reference"]
MemoryScope = Literal["global", "project"]
MemoryLookupScope = Literal["auto", "global", "project"]
MemoryLookupType = Literal["all", "user", "rule", "project", "reference"]


class MemoryRecordSchema(BaseModel):
    name: str = Field(..., description="记忆名称。")
    type: MemoryType = Field(..., description="记忆类型。")
    description: str = Field(..., description="记忆概述。")
    body: str = Field(..., description="完整记忆内容。")


class MemoryWriteSchema(MemoryRecordSchema):
    scope: MemoryScope = Field(..., description="记忆作用域。")


class MemoryExtractionBatchSchema(BaseModel):
    memories: list[MemoryWriteSchema] = Field(default_factory=list)


class MemoryConsolidationBatchSchema(BaseModel):
    memories: list[MemoryRecordSchema] = Field(default_factory=list)


class LoadMemoryInputSchema(BaseModel):
    memory_name: str | None = Field(
        default=None,
        description="要加载的记忆名称。不传时按 scope 和 memory_type 列出记忆摘要。",
    )
    scope: MemoryLookupScope = Field(
        default="auto",
        description="记忆范围。auto 表示优先项目记忆，再查全局记忆。",
    )
    memory_type: MemoryLookupType = Field(
        default="all",
        description="记忆类型过滤。不传时不过滤类型。",
    )


class WriteMemoryInputSchema(BaseModel):
    name: str = Field(..., description="记忆名称。")
    type: MemoryType = Field(..., description="记忆类型。")
    description: str = Field(..., description="记忆概述。")
    body: str = Field(..., description="完整记忆内容。")
    scope: MemoryScope = Field(..., description="记忆作用域。")
