from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field


SubagentMode = Literal["read_only", "review", "implement"]
SubagentRole = Literal["subagent", "teammate"]


class SubagentTaskSchema(BaseModel):
    task_id: str = Field(..., description="????????")
    name: str = Field(..., description="??????")
    description: str = Field(..., description="????????")
    mode: SubagentMode = Field(
        default="read_only",
        description="? agent ????? read_only?review ? implement?",
    )
    expected_output: str = Field(
        default="????????????",
        description="??? agent ????????",
    )
    read_only: bool = Field(default=True, description="??????????")
    agent_role: SubagentRole = Field(
        default="subagent",
        description="????????? subagent ???? teammate?",
    )
    actor_name: str | None = Field(
        default=None,
        description="??????????? teammate ???",
    )
    enable_agent_team_tools: bool = Field(
        default=False,
        description="?????? agent team ???????",
    )


class SpawnSubagentInputSchema(BaseModel):
    description: str = Field(..., description="????? agent ??????")


class SpawnSubagentsInputSchema(BaseModel):
    tasks: list[SubagentTaskSchema] = Field(
        ...,
        description="?????????????",
    )
    max_workers: int = Field(default=3, ge=1, le=8, description="????? agent ???")


class SubagentResultSchema(BaseModel):
    task_id: str
    name: str
    success: bool
    summary: str
    findings: list[str] = Field(default_factory=list)
    suggestions: list[str] = Field(default_factory=list)
    related_files: list[str] = Field(default_factory=list)
    error: str | None = None
