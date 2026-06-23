from __future__ import annotations

from pydantic import BaseModel, Field


class RunCommandInputSchema(BaseModel):
    command: str = Field(..., description="要执行的命令行命令。")
    timeout_seconds: int = Field(
        default=10,
        ge=1,
        le=60,
        description="命令超时时间，单位秒。",
    )
    run_in_background: bool = Field(
        default=False,
        description="是否显式要求在后台执行这个命令。",
    )
