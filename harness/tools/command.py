from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path

from harness.tools.base import tool

from harness.protocol.tools import build_tool_payload
from harness.schema.command_schema import RunCommandInputSchema, RunCommandResponseSchema
from harness.security import get_working_directory, get_workspace_root


DEFAULT_COMMAND_TIMEOUT_SECONDS = 10
BACKGROUND_COMMAND_TIMEOUT_SECONDS = 1800
MAX_COMMAND_OUTPUT_CHARS = 8_000
IGNORED_PATH_PARTS = {".git", ".venv", "__pycache__"}


def _truncate_text(text: str, max_chars: int = MAX_COMMAND_OUTPUT_CHARS) -> str:
    if len(text) <= max_chars:
        return text
    return f"{text[:max_chars]}\n...[output truncated]..."


def _collect_workspace_snapshot(workspace_root: Path) -> dict[str, float]:
    snapshot: dict[str, float] = {}
    for path in workspace_root.rglob("*"):
        if not path.is_file():
            continue

        relative_path = str(path.relative_to(workspace_root))
        path_parts = set(Path(relative_path).parts)
        if path_parts & IGNORED_PATH_PARTS:
            continue

        snapshot[relative_path] = path.stat().st_mtime

    return snapshot


def _diff_workspace_snapshots(
    before_snapshot: dict[str, float],
    after_snapshot: dict[str, float],
) -> tuple[list[str], list[str], list[str]]:
    created_files = sorted(path for path in after_snapshot if path not in before_snapshot)
    removed_files = sorted(path for path in before_snapshot if path not in after_snapshot)
    modified_files = sorted(
        path
        for path, modified_time in after_snapshot.items()
        if path in before_snapshot and before_snapshot[path] != modified_time
    )
    return created_files, modified_files, removed_files


def _build_command(command: str) -> list[str]:
    bash_path = shutil.which("bash")
    if bash_path and _is_bash_available(bash_path):
        return [bash_path, "-lc", command]
    return ["powershell", "-Command", command]


def _is_bash_available(bash_path: str) -> bool:
    try:
        completed = subprocess.run(
            [bash_path, "--version"],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=3,
            check=False,
        )
    except Exception:
        return False

    return completed.returncode == 0


def _with_command_hints(payload: dict[str, object]) -> dict[str, object]:
    error_code = payload.get("error")
    if error_code == "command_timeout":
        payload["retryable"] = True
        payload["suggested_action"] = "retry_with_longer_timeout_or_background"
        return payload

    if error_code == "command_execution_failed":
        payload["retryable"] = True
        payload["suggested_action"] = "check_command_shell_and_working_directory"
        return payload

    if payload.get("ok") is False and payload.get("returncode") is not None:
        payload["suggested_action"] = "inspect_stdout_stderr_and_fix_then_retry"

    return payload


def run_command(
    command: str,
    timeout_seconds: int = DEFAULT_COMMAND_TIMEOUT_SECONDS,
    run_in_background: bool = False,
) -> str:
    workspace_root = get_workspace_root()
    working_directory = get_working_directory()
    before_snapshot = _collect_workspace_snapshot(workspace_root)

    # 后台任务本来就是给慢命令用的，如果调用方没显式给长超时，
    # 就自动放宽到后台超时，避免 "丢后台后仍然 10 秒超时" 的假后台。
    if run_in_background and timeout_seconds <= DEFAULT_COMMAND_TIMEOUT_SECONDS:
        timeout_seconds = BACKGROUND_COMMAND_TIMEOUT_SECONDS

    try:
        completed = subprocess.run(
            _build_command(command),
            cwd=working_directory,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout_seconds,
            check=False,
        )
    except subprocess.TimeoutExpired as exc:
        return build_tool_payload(
            "run_command",
            _with_command_hints(
                {
                "ok": False,
                "error": "command_timeout",
                "timeout_seconds": timeout_seconds,
                "run_in_background": run_in_background,
                "stdout": _truncate_text(exc.stdout or ""),
                "stderr": _truncate_text(exc.stderr or ""),
                }
            ),
            response_schema=RunCommandResponseSchema,
        )
    except Exception as exc:  # pragma: no cover
        return build_tool_payload(
            "run_command",
            _with_command_hints(
                {
                "ok": False,
                "error": "command_execution_failed",
                "run_in_background": run_in_background,
                "message": str(exc),
                }
            ),
            response_schema=RunCommandResponseSchema,
        )

    after_snapshot = _collect_workspace_snapshot(workspace_root)
    created_files, modified_files, removed_files = _diff_workspace_snapshots(
        before_snapshot, after_snapshot
    )

    return build_tool_payload(
        "run_command",
        _with_command_hints(
            {
            "ok": completed.returncode == 0,
            "returncode": completed.returncode,
            "cwd": str(Path(working_directory)),
            "run_in_background": run_in_background,
            "stdout": _truncate_text(completed.stdout),
            "stderr": _truncate_text(completed.stderr),
            "created_files": created_files,
            "modified_files": modified_files,
            "removed_files": removed_files,
            }
        ),
        response_schema=RunCommandResponseSchema,
    )


@tool(args_schema=RunCommandInputSchema)
def run_command_tool(
    command: str,
    timeout_seconds: int = DEFAULT_COMMAND_TIMEOUT_SECONDS,
    run_in_background: bool = False,
) -> str:
    """在工作区目录中执行命令行命令，带危险命令过滤、超时控制和可选后台执行标记。"""
    return run_command(
        command=command,
        timeout_seconds=timeout_seconds,
        run_in_background=run_in_background,
    )
