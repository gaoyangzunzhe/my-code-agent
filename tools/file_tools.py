from __future__ import annotations

import json
from pathlib import Path

from langchain_core.tools import tool
from pydantic import BaseModel, Field

from utils.cecurity import format_display_path, get_workspace_root, resolve_path, validate_file_operation


MAX_FILE_CONTENT_CHARS = 20_000
IGNORED_PATH_PARTS = {".git", ".venv", "__pycache__"}


class ReadFileInput(BaseModel):
    file_path: str = Field(..., description="要读取的文件路径，支持相对工作区路径。")
    max_chars: int = Field(
        default=MAX_FILE_CONTENT_CHARS,
        ge=1,
        le=200_000,
        description="最多返回多少字符。",
    )


class EditFileInput(BaseModel):
    file_path: str = Field(..., description="要编辑的文件路径。")
    old_text: str = Field(..., description="将被替换的原文本。")
    new_text: str = Field(..., description="替换后的新文本。")
    replace_all: bool = Field(default=False, description="是否替换全部匹配内容。")


class WriteFileInput(BaseModel):
    file_path: str = Field(..., description="要写入的文件路径。")
    content: str = Field(..., description="完整文件内容。")
    overwrite: bool = Field(default=True, description="如果文件已存在，是否允许覆盖。")


class SearchPathsInput(BaseModel):
    query: str = Field(default="", description="按文件名或相对路径模糊搜索的关键词。")
    glob_pattern: str = Field(
        default="**/*",
        description="文件匹配模式，例如 **/*.py。",
    )
    limit: int = Field(default=50, ge=1, le=200, description="最多返回多少条结果。")


def _truncate_text(text: str, max_chars: int) -> str:
    if len(text) <= max_chars:
        return text
    return f"{text[:max_chars]}\n...[content truncated]..."


@tool(args_schema=ReadFileInput)
def read_file_tool(file_path: str, max_chars: int = MAX_FILE_CONTENT_CHARS) -> str:
    """读取工作区内文件内容。"""
    safe_path = resolve_path(file_path)

    if not safe_path.exists():
        return json.dumps({"ok": False, "error": "file_not_found"}, ensure_ascii=False)
    if not safe_path.is_file():
        return json.dumps({"ok": False, "error": "not_a_file"}, ensure_ascii=False)

    is_allowed, error_code, error_message = validate_file_operation(safe_path, "read")
    if not is_allowed:
        return json.dumps({"ok": False, "error": error_code, "message": error_message}, ensure_ascii=False)

    content = safe_path.read_text(encoding="utf-8")
    return json.dumps(
        {
            "ok": True,
            "path": format_display_path(safe_path),
            "content": _truncate_text(content, max_chars),
        },
        ensure_ascii=False,
    )


@tool(args_schema=EditFileInput)
def edit_file_tool(file_path: str, old_text: str, new_text: str, replace_all: bool = False) -> str:
    """替换工作区内文件中的文本。"""
    safe_path = resolve_path(file_path)

    if not safe_path.exists():
        return json.dumps({"ok": False, "error": "file_not_found"}, ensure_ascii=False)
    if not safe_path.is_file():
        return json.dumps({"ok": False, "error": "not_a_file"}, ensure_ascii=False)

    is_allowed, error_code, error_message = validate_file_operation(safe_path, "edit")
    if not is_allowed:
        return json.dumps({"ok": False, "error": error_code, "message": error_message}, ensure_ascii=False)

    original_content = safe_path.read_text(encoding="utf-8")
    if old_text not in original_content:
        return json.dumps({"ok": False, "error": "old_text_not_found"}, ensure_ascii=False)

    if replace_all:
        updated_content = original_content.replace(old_text, new_text)
        replace_count = original_content.count(old_text)
    else:
        updated_content = original_content.replace(old_text, new_text, 1)
        replace_count = 1

    safe_path.write_text(updated_content, encoding="utf-8")
    return json.dumps(
        {
            "ok": True,
            "path": format_display_path(safe_path),
            "replace_count": replace_count,
        },
        ensure_ascii=False,
    )


@tool(args_schema=WriteFileInput)
def write_file_tool(file_path: str, content: str, overwrite: bool = True) -> str:
    """写入工作区内文件，可用于新建文件或整体覆盖文件。"""
    safe_path = resolve_path(file_path)

    is_allowed, error_code, error_message = validate_file_operation(safe_path, "write")
    if not is_allowed:
        return json.dumps({"ok": False, "error": error_code, "message": error_message}, ensure_ascii=False)

    if safe_path.exists() and not overwrite:
        return json.dumps({"ok": False, "error": "file_already_exists"}, ensure_ascii=False)

    safe_path.parent.mkdir(parents=True, exist_ok=True)
    safe_path.write_text(content, encoding="utf-8")
    return json.dumps(
        {
            "ok": True,
            "path": format_display_path(safe_path),
            "bytes_written": len(content.encode("utf-8")),
        },
        ensure_ascii=False,
    )


@tool(args_schema=SearchPathsInput)
def search_paths_tool(query: str = "", glob_pattern: str = "**/*", limit: int = 50) -> str:
    """搜索工作区内的文件路径列表。"""
    workspace_root = get_workspace_root()
    normalized_query = query.lower().strip()
    matches: list[str] = []

    for path in workspace_root.glob(glob_pattern):
        if not path.is_file():
            continue

        relative_path = str(path.relative_to(workspace_root))
        path_parts = set(Path(relative_path).parts)
        if path_parts & IGNORED_PATH_PARTS:
            continue

        if normalized_query and normalized_query not in relative_path.lower() and normalized_query not in path.name.lower():
            continue

        matches.append(relative_path)
        if len(matches) >= limit:
            break

    return json.dumps(
        {
            "ok": True,
            "count": len(matches),
            "paths": matches,
        },
        ensure_ascii=False,
    )
