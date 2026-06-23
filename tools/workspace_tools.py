from __future__ import annotations

import json

from langchain_core.tools import tool
from pydantic import BaseModel, Field

from utils.cecurity import (
    format_display_path,
    get_working_directory,
    get_workspace_root,
    set_working_directory,
)


class SetWorkingDirectoryInput(BaseModel):
    directory_path: str = Field(
        ...,
        description="要切换到的目录路径，支持相对于工作区根目录的相对路径。",
    )


@tool(args_schema=SetWorkingDirectoryInput)
def set_working_directory_tool(directory_path: str) -> str:
    """切换当前默认工作目录，后续相对路径文件操作和命令执行都会基于该目录。"""
    try:
        current_directory = set_working_directory(directory_path)
    except ValueError as exc:
        return json.dumps(
            {
                "ok": False,
                "error": str(exc),
            },
            ensure_ascii=False,
        )

    workspace_root = get_workspace_root()
    return json.dumps(
        {
            "ok": True,
            "workspace_root": str(workspace_root),
            "working_directory": str(current_directory),
            "working_directory_display": format_display_path(current_directory),
        },
        ensure_ascii=False,
    )


@tool
def get_working_directory_tool() -> str:
    """获取当前默认工作目录和工作区根目录。"""
    workspace_root = get_workspace_root()
    working_directory = get_working_directory()
    return json.dumps(
        {
            "ok": True,
            "workspace_root": str(workspace_root),
            "working_directory": str(working_directory),
            "working_directory_display": format_display_path(working_directory),
        },
        ensure_ascii=False,
    )
