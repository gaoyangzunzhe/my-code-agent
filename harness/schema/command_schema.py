from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

from harness.schema.tool_response_schema import ToolResponseSchema


class RunCommandInputSchema(BaseModel):
    command: str = Field(..., description="要执行的命令行命令。")
    timeout_seconds: int = Field(
        default=10,
        ge=1,
        le=1800,
        description="命令超时时间，单位秒。后台任务建议放宽到 1800 秒。",
    )
    run_in_background: bool = Field(
        default=False,
        description="是否显式要求在后台执行该命令。",
    )


class RunCommandResponseSchema(ToolResponseSchema):
    action: Literal["run_command"]
    returncode: int | None = None
    cwd: str | None = None
    run_in_background: bool | None = None
    stdout: str | None = None
    stderr: str | None = None
    created_files: list[str] = Field(default_factory=list)
    modified_files: list[str] = Field(default_factory=list)
    removed_files: list[str] = Field(default_factory=list)
    timeout_seconds: int | None = None
