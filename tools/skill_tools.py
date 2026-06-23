from __future__ import annotations

import json

from langchain_core.tools import tool
from pydantic import BaseModel, Field

from utils.skills import load_skill


class LoadSkillInput(BaseModel):
    skill_name: str = Field(..., description="skill 的目录名或 name。")


@tool(args_schema=LoadSkillInput)
def load_skill_tool(skill_name: str) -> str:
    """加载某个 skill 的详细说明，供模型在当前任务里参考。"""
    try:
        skill = load_skill(skill_name)
    except ValueError as exc:
        return json.dumps(
            {
                "ok": False,
                "error": str(exc),
            },
            ensure_ascii=False,
        )

    return json.dumps(
        {
            "ok": True,
            "skill": skill,
            "content": skill["content"],
        },
        ensure_ascii=False,
    )
