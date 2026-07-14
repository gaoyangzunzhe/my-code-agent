from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field


SubagentMode = Literal["read_only", "review", "implement"]


class SubagentTaskSchema(BaseModel):
    task_id: str = Field(..., description="子任务唯一标识。")
    name: str = Field(..., description="子任务名称。")
    description: str = Field(..., description="子任务详细说明。")
    mode: SubagentMode = Field(
        default="read_only", description="子 agent 模式，可选 read_only、review 或 implement。"
    )
    expected_output: str = Field(
        default="返回简洁摘要和关键证据。", description="期望子 agent 返回的结果形式。"
    )
    read_only: bool = Field(default=True, description="是否只允许只读执行。")


class SpawnSubagentInputSchema(BaseModel):
    description: str = Field(..., description="交给单个子 agent 的任务描述。")


class SpawnSubagentsInputSchema(BaseModel):
    tasks: list[SubagentTaskSchema] = Field(
        ..., description="需要并发执行的一组子任务。"
    )
    max_workers: int = Field(default=3, ge=1, le=8, description="最大并发子 agent 数量。")


class SubagentResultSchema(BaseModel):
    task_id: str
    name: str
    success: bool
    summary: str
    findings: list[str] = Field(default_factory=list)
    suggestions: list[str] = Field(default_factory=list)
    related_files: list[str] = Field(default_factory=list)
    error: str | None = None
