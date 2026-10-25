from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field


TaskStatus = Literal["pending", "in_progress", "complete"]


class TaskSchema(BaseModel):
    id: int
    subject: str
    description: str
    status: TaskStatus
    owner: str | None = None
    blockedBy: list[int] = Field(default_factory=list)


class CreateTaskInputSchema(BaseModel):
    subject: str = Field(..., description="任务标题。")
    description: str = Field(..., description="任务详细描述。")
    blockedBy: list[int] = Field(default_factory=list, description="当前任务依赖的任务 id 列表。")


class TaskIdInputSchema(BaseModel):
    task_id: int = Field(..., description="任务 id。")
