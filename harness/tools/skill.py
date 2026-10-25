from __future__ import annotations

import json

from harness.tools.base import tool
from pydantic import BaseModel, Field

from harness.protocol.tools import build_tool_error, build_tool_success
from harness.skills.service import load_skill


class LoadSkillInput(BaseModel):
    skill_name: str = Field(..., description="skill 的目录名或 name。")


@tool(args_schema=LoadSkillInput)
def load_skill_tool(skill_name: str) -> str:
    """加载某个 skill 的详细说明，供模型在当前任务里参考。"""
    try:
        skill = load_skill(skill_name)
    except ValueError as exc:
        return build_tool_error("load_skill", str(exc))

    return build_tool_success(
        "load_skill",
        skill=skill,
        content=skill["content"],
        content_length=len(skill["content"]),
    )
