from __future__ import annotations

import heapq
import json
from pathlib import Path
from typing import Any

from harness.tools.base import tool

from harness.editing import apply_file_edits, read_file_snapshot, replace_text_in_file, write_text_file
from harness.protocol.tools import build_tool_error, build_tool_payload, build_tool_success
from harness.schema.file_schema import (
    ApplyFileEditsInputSchema,
    EditFileInputSchema,
    FileEditOperationSchema,
    FileMutationResponseSchema,
    ReadFileInputSchema,
    ReadFileResponseSchema,
    SearchPathsResponseSchema,
    SearchPathsInputSchema,
    SearchTextInputSchema,
    SearchTextResponseSchema,
    WriteFileInputSchema,
)
from harness.security import get_workspace_root, resolve_path, validate_file_operation


MAX_FILE_CONTENT_CHARS = 20_000
IGNORED_PATH_PARTS = {".git", ".venv", "__pycache__"}
MAX_TEXT_SEARCH_FILE_BYTES = 1_000_000


def _normalize_operations(
    operations: list[FileEditOperationSchema | dict[str, Any]],
) -> list[FileEditOperationSchema]:
    normalized_operations: list[FileEditOperationSchema] = []
    for operation in operations:
        if isinstance(operation, FileEditOperationSchema):
            normalized_operations.append(operation)
            continue
        normalized_operations.append(FileEditOperationSchema.model_validate(operation))
    return normalized_operations


def _iter_searchable_entries(
    glob_pattern: str,
    *,
    include_files: bool,
    include_directories: bool,
):
    workspace_root = get_workspace_root()
    for path in workspace_root.glob(glob_pattern):
        is_file = path.is_file()
        is_directory = path.is_dir()

        if is_file and not include_files:
            continue
        if is_directory and not include_directories:
            continue
        if not is_file and not is_directory:
            continue

        relative_path = path.relative_to(workspace_root).as_posix()
        path_parts = set(Path(relative_path).parts)
        if path_parts & IGNORED_PATH_PARTS:
            continue

        yield path, relative_path, ("file" if is_file else "directory")


def _iter_searchable_files(glob_pattern: str):
    for path, relative_path, entry_type in _iter_searchable_entries(
        glob_pattern,
        include_files=True,
        include_directories=False,
    ):
        if entry_type != "file":
            continue
        yield path, relative_path


def _search_path_sort_key(item: tuple[Path, str, str]) -> tuple[int, int, str]:
    return (
        len(Path(item[1]).parts),
        0 if item[2] == "directory" else 1,
        item[1].lower(),
    )


def _iter_matching_searchable_entries(
    glob_pattern: str,
    *,
    include_files: bool,
    include_directories: bool,
    normalized_query: str,
):
    for path, relative_path, entry_type in _iter_searchable_entries(
        glob_pattern,
        include_files=include_files,
        include_directories=include_directories,
    ):
        if normalized_query:
            path_lower = relative_path.lower()
            name_lower = Path(relative_path).name.lower()
            if normalized_query not in path_lower and normalized_query not in name_lower:
                continue

        yield path, relative_path, entry_type


def _with_file_error_hints(
    action: str,
    payload: dict[str, Any],
) -> dict[str, Any]:
    error_code = str(payload.get("error", ""))

    if error_code == "edit_conflict":
        payload["retryable"] = True
        payload["suggested_action"] = "re_read_then_retry"
        payload["conflict_type"] = "content_changed"
        return payload

    if error_code == "edit_conflict_retry_failed":
        payload["retryable"] = True
        payload["suggested_action"] = "re_read_replan_then_retry"
        payload["conflict_type"] = "content_changed_after_retry"
        return payload

    if error_code in {
        "old_text_not_found",
        "replace_block_target_not_found",
        "delete_block_target_not_found",
        "insert_before_anchor_not_found",
        "insert_after_anchor_not_found",
    }:
        payload["retryable"] = True
        payload["suggested_action"] = "re_read_then_adjust_edit"
        payload["conflict_type"] = "edit_target_missing"
        return payload

    if error_code == "write_failed":
        payload["retryable"] = True
        payload["suggested_action"] = "retry_write_or_check_permissions"
        return payload

    if error_code == "file_not_found":
        payload["retryable"] = action == "apply_file_edits" and bool(payload.get("create_if_missing"))
        payload["suggested_action"] = "verify_path_or_create_file"
        return payload

    if error_code == "not_a_file":
        payload["retryable"] = False
        payload["suggested_action"] = "verify_target_path_points_to_file"
        return payload

    if error_code.startswith("python_syntax_error"):
        payload["retryable"] = True
        payload["suggested_action"] = "fix_python_syntax_then_retry"
        return payload

    return payload


@tool(args_schema=ReadFileInputSchema)
def read_file_tool(file_path: str, max_chars: int = MAX_FILE_CONTENT_CHARS) -> str:
    """Read a file inside the workspace and return content plus a version hash."""
    safe_path = resolve_path(file_path)

    if not safe_path.exists():
        return build_tool_error(
            "read_file",
            "file_not_found",
            response_schema=ReadFileResponseSchema,
            retryable=False,
            suggested_action="verify_path",
        )
    if not safe_path.is_file():
        return build_tool_error(
            "read_file",
            "not_a_file",
            response_schema=ReadFileResponseSchema,
            retryable=False,
            suggested_action="verify_target_path_points_to_file",
        )

    is_allowed, error_code, error_message = validate_file_operation(safe_path, "read")
    if not is_allowed:
        return build_tool_error(
            "read_file",
            error_code or "permission_denied",
            error_message,
            response_schema=ReadFileResponseSchema,
            retryable=False,
            suggested_action="check_permissions_or_workspace_boundary",
        )

    snapshot = read_file_snapshot(safe_path, max_chars)
    return build_tool_success(
        "read_file",
        response_schema=ReadFileResponseSchema,
        **snapshot,
    )


@tool(args_schema=EditFileInputSchema)
def edit_file_tool(
    file_path: str,
    old_text: str,
    new_text: str,
    replace_all: bool = False,
    expected_hash: str | None = None,
    validate_python: bool = False,
) -> str:
    """Replace text in a file with version checks and atomic writes."""
    safe_path = resolve_path(file_path)

    if not safe_path.exists():
        return build_tool_error(
            "edit_file",
            "file_not_found",
            response_schema=FileMutationResponseSchema,
            retryable=False,
            suggested_action="verify_path",
        )
    if not safe_path.is_file():
        return build_tool_error(
            "edit_file",
            "not_a_file",
            response_schema=FileMutationResponseSchema,
            retryable=False,
            suggested_action="verify_target_path_points_to_file",
        )

    is_allowed, error_code, error_message = validate_file_operation(safe_path, "edit")
    if not is_allowed:
        return build_tool_error(
            "edit_file",
            error_code or "permission_denied",
            error_message,
            response_schema=FileMutationResponseSchema,
            retryable=False,
            suggested_action="check_permissions_or_workspace_boundary",
        )

    result = replace_text_in_file(
        safe_path,
        old_text=old_text,
        new_text=new_text,
        replace_all=replace_all,
        expected_hash=expected_hash,
        validate_python=validate_python,
        auto_retry_on_conflict=True,
    )
    return build_tool_payload(
        "edit_file",
        _with_file_error_hints("edit_file", result),
        response_schema=FileMutationResponseSchema,
    )


@tool(args_schema=WriteFileInputSchema)
def write_file_tool(
    file_path: str,
    content: str,
    overwrite: bool = True,
    expected_hash: str | None = None,
    validate_python: bool = False,
) -> str:
    """Write a full file with optional version checks and atomic replacement."""
    safe_path = resolve_path(file_path)

    is_allowed, error_code, error_message = validate_file_operation(safe_path, "write")
    if not is_allowed:
        return build_tool_error(
            "write_file",
            error_code or "permission_denied",
            error_message,
            response_schema=FileMutationResponseSchema,
            retryable=False,
            suggested_action="check_permissions_or_workspace_boundary",
        )

    result = write_text_file(
        safe_path,
        content,
        overwrite=overwrite,
        expected_hash=expected_hash,
        validate_python=validate_python,
    )
    return build_tool_payload(
        "write_file",
        _with_file_error_hints("write_file", result),
        response_schema=FileMutationResponseSchema,
    )


@tool(args_schema=ApplyFileEditsInputSchema)
def apply_file_edits_tool(
    file_path: str,
    operations: list[FileEditOperationSchema | dict[str, Any]],
    expected_hash: str | None = None,
    create_if_missing: bool = False,
    validate_python: bool = False,
) -> str:
    """Apply structured incremental edits with conflict detection and atomic writes."""
    safe_path = resolve_path(file_path)
    operation_name = "write" if create_if_missing and not safe_path.exists() else "edit"

    is_allowed, error_code, error_message = validate_file_operation(
        safe_path, operation_name
    )
    if not is_allowed:
        return build_tool_error(
            "apply_file_edits",
            error_code or "permission_denied",
            error_message,
            response_schema=FileMutationResponseSchema,
            retryable=False,
            suggested_action="check_permissions_or_workspace_boundary",
        )

    normalized_operations = _normalize_operations(operations)
    result = apply_file_edits(
        safe_path,
        operations=normalized_operations,
        expected_hash=expected_hash,
        create_if_missing=create_if_missing,
        validate_python=validate_python,
        auto_retry_on_conflict=True,
    )
    return build_tool_payload(
        "apply_file_edits",
        _with_file_error_hints("apply_file_edits", result),
        response_schema=FileMutationResponseSchema,
    )


@tool(args_schema=SearchPathsInputSchema)
def search_paths_tool(
    query: str = "",
    glob_pattern: str = "**/*",
    include_files: bool = True,
    include_directories: bool = True,
    limit: int = 50,
) -> str:
    """Search file paths inside the workspace."""
    normalized_query = query.lower().strip()
    matches: list[str] = []
    entries: list[dict[str, str]] = []

    searchable_entries = heapq.nsmallest(
        limit,
        _iter_matching_searchable_entries(
            glob_pattern,
            include_files=include_files,
            include_directories=include_directories,
            normalized_query=normalized_query,
        ),
        key=_search_path_sort_key,
    )

    for _path, relative_path, entry_type in searchable_entries:
        matches.append(relative_path)
        entries.append(
            {
                "path": relative_path,
                "type": entry_type,
            }
        )
        if len(matches) >= limit:
            break

    return build_tool_success(
        "search_paths",
        response_schema=SearchPathsResponseSchema,
        count=len(matches),
        paths=matches,
        entries=entries,
    )


@tool(args_schema=SearchTextInputSchema)
def search_text_tool(
    query: str,
    glob_pattern: str = "**/*",
    case_sensitive: bool = False,
    context_lines: int = 0,
    limit: int = 50,
) -> str:
    """Search plain text across workspace files for TODOs, config keys, logs, or error strings."""
    normalized_query = query if case_sensitive else query.lower()
    matches: list[dict[str, Any]] = []
    truncated = False

    for path, relative_path in _iter_searchable_files(glob_pattern):
        try:
            if path.stat().st_size > MAX_TEXT_SEARCH_FILE_BYTES:
                continue
            content = path.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue

        lines = content.splitlines()
        for index, line in enumerate(lines):
            haystack = line if case_sensitive else line.lower()
            if normalized_query not in haystack:
                continue

            before_start = max(0, index - context_lines)
            after_end = min(len(lines), index + context_lines + 1)
            matches.append(
                {
                    "path": relative_path,
                    "line_number": index + 1,
                    "line": line,
                    "before_context": lines[before_start:index],
                    "after_context": lines[index + 1 : after_end],
                }
            )

            if len(matches) >= limit:
                truncated = True
                break

        if truncated:
            break

    return build_tool_success(
        "search_text",
        response_schema=SearchTextResponseSchema,
        count=len(matches),
        truncated=truncated,
        matches=matches,
    )
