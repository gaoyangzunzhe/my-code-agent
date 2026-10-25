from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Callable

from harness.memory import run_memory_pipeline
from harness.security import get_workspace_root
from harness.security import validate_file_operation, validate_command_security
from harness.runtime.validation import (
    get_modified_files,
    get_validation_state,
    mark_file_modified,
    mark_validation_requested,
    mark_validation_result,
)


HookResult = tuple[bool, str | None]
BeforeLlmHook = Callable[[dict[str, Any]], HookResult]
BeforeToolHook = Callable[[str, dict[str, Any]], HookResult]
AfterToolHook = Callable[[str, dict[str, Any], str], str]
BeforeExitHook = Callable[[list[dict[str, Any]]], None]


def _noop_before_llm_hook(payload: dict[str, Any]) -> HookResult:
    return True, None


def _validation_before_llm_hook(payload: dict[str, Any]) -> HookResult:
    state = get_validation_state()
    if not state.validation_required:
        return True, None
    if state.validation_requested:
        return True, None

    modified_files = get_modified_files()
    if not modified_files:
        return True, None

    state.validation_requested = True
    validation_instruction = "\n".join(
        [
            "你本轮已经修改了文件，但还没有完成统一验证。",
            "请先根据本轮修改的文件类型选择最合适的验证方式，再继续。",
            "验证规则：",
            "- 如果改动包含 html/css/js/ts/tsx/jsx/vue 等前端文件，优先调用 `review_frontend_tool`。",
            "- 如果改动主要是 Python 文件，至少重新读取关键文件并检查结构；必要时调用命令行或 code-review skill 做进一步验证。",
            "- 如果改动是多文件逻辑修改，优先做一轮 review，而不是直接宣布完成。",
            "- 如果验证发现问题，继续修改并再次验证。",
            "本轮已修改文件:",
            *[f"- {file_path}" for file_path in modified_files],
        ]
    )
    return False, validation_instruction


def _noop_after_tool_hook(tool_name: str, tool_args: dict[str, Any], tool_output: str) -> str:
    return tool_output


def _noop_before_exit_hook(messages: list[dict[str, Any]]) -> None:
    return None


def _memory_before_exit_hook(messages: list[dict[str, Any]]) -> None:
    run_memory_pipeline(messages)


def _permission_before_tool_hook(tool_name: str, tool_args: dict[str, Any]) -> HookResult:
    if tool_name == "run_command_tool":
        command = str(tool_args.get("command", ""))
        is_allowed, error_code, error_message = validate_command_security(command)
        if is_allowed:
            return True, None
        return False, _build_error_output(error_code, error_message)

    if tool_name == "write_file_tool":
        file_path = str(tool_args.get("file_path", ""))
        is_allowed, error_code, error_message = validate_file_operation(file_path, "write")
        if is_allowed:
            return True, None
        return False, _build_error_output(error_code, error_message)

    if tool_name == "edit_file_tool":
        file_path = str(tool_args.get("file_path", ""))
        is_allowed, error_code, error_message = validate_file_operation(file_path, "edit")
        if is_allowed:
            return True, None
        return False, _build_error_output(error_code, error_message)

    if tool_name == "apply_file_edits_tool":
        file_path = str(tool_args.get("file_path", ""))
        operation_name = "write" if bool(tool_args.get("create_if_missing")) else "edit"
        is_allowed, error_code, error_message = validate_file_operation(
            file_path, operation_name
        )
        if is_allowed:
            return True, None
        return False, _build_error_output(error_code, error_message)

    if tool_name == "read_file_tool":
        file_path = str(tool_args.get("file_path", ""))
        is_allowed, error_code, error_message = validate_file_operation(file_path, "read")
        if is_allowed:
            return True, None
        return False, _build_error_output(error_code, error_message)

    if tool_name == "search_paths_tool":
        return True, None

    return True, None


def _build_error_output(error_code: str | None, error_message: str | None) -> str:
    return json.dumps(
        {
            "ok": False,
            "error": error_code or "permission_denied",
            "message": error_message or "Permission denied.",
        },
        ensure_ascii=False,
    )


def _append_validation(tool_output: str, validation: dict[str, Any]) -> str:
    try:
        payload = json.loads(tool_output)
    except json.JSONDecodeError:
        return tool_output

    payload["validation"] = validation
    return json.dumps(payload, ensure_ascii=False)


def _infer_expected_extensions(command: str) -> list[str]:
    normalized_command = command.lower()
    keyword_extension_map = {
        "docx": ".docx",
        "pdf": ".pdf",
        "xlsx": ".xlsx",
        "csv": ".csv",
        "pptx": ".pptx",
    }

    expected_extensions: list[str] = []
    for keyword, extension in keyword_extension_map.items():
        if keyword in normalized_command and extension not in expected_extensions:
            expected_extensions.append(extension)

    return expected_extensions


def _should_validate_command_artifact(command: str) -> bool:
    normalized_command = command.lower().strip()

    non_artifact_commands = [
        "pip install",
        "python -m pip install",
        ".venv\\scripts\\python -m pip install",
        ".venv\\scripts\\python.exe -m pip install",
        "./.venv/scripts/python -m pip install",
        ".venv/scripts/python.exe -m pip install",
        "npm install",
        "pnpm install",
        "yarn add",
        "apt install",
        "apt-get install",
    ]

    for prefix in non_artifact_commands:
        if prefix in normalized_command:
            return False

    return True


def _artifact_validation_after_tool_hook(tool_name: str, tool_args: dict[str, Any], tool_output: str) -> str:
    if tool_name in {"write_file_tool", "edit_file_tool", "apply_file_edits_tool"}:
        file_path = tool_args.get("file_path")
        if not file_path:
            return tool_output

        target_path = Path(str(file_path))
        if not target_path.is_absolute():
            target_path = get_workspace_root() / target_path

        try:
            path_exists = target_path.exists()
        except OSError as exc:
            validation = {
                "ok": False,
                "error": "path_validation_failed",
                "message": f"路径校验跳过: {exc}",
                "path": str(target_path),
            }
            return _append_validation(tool_output, validation)

        validation = {
            "ok": path_exists,
            "message": "目标文件已存在。" if path_exists else "目标文件不存在，工具结果需要重新检查。",
            "path": str(target_path),
        }
        return _append_validation(tool_output, validation)

    if tool_name != "run_command_tool":
        return tool_output

    try:
        payload = json.loads(tool_output)
    except json.JSONDecodeError:
        return tool_output

    if not payload.get("ok"):
        return tool_output

    command = str(tool_args.get("command", ""))
    if not _should_validate_command_artifact(command):
        return tool_output

    expected_extensions = _infer_expected_extensions(command)
    if not expected_extensions:
        return tool_output

    created_files = payload.get("created_files", [])
    matching_files = [
        file_path
        for file_path in created_files
        if any(str(file_path).lower().endswith(extension) for extension in expected_extensions)
    ]

    if matching_files:
        validation = {
            "ok": True,
            "message": f"命令执行后检测到目标产物: {', '.join(matching_files)}",
            "matched_files": matching_files,
        }
        return _append_validation(tool_output, validation)

    validation = {
        "ok": False,
        "message": f"命令执行成功，但没有检测到预期产物类型 {', '.join(expected_extensions)}。不要仅凭脚本创建成功就宣布任务完成。",
        "expected_extensions": expected_extensions,
        "created_files": created_files,
    }
    return _append_validation(tool_output, validation)


def _validation_state_after_tool_hook(
    tool_name: str,
    tool_args: dict[str, Any],
    tool_output: str,
) -> str:
    try:
        payload = json.loads(tool_output)
    except json.JSONDecodeError:
        return tool_output

    if tool_name in {"edit_file_tool", "apply_file_edits_tool", "write_file_tool"}:
        if payload.get("ok"):
            file_path = tool_args.get("file_path")
            if isinstance(file_path, str) and file_path.strip():
                mark_file_modified(file_path)
        return tool_output

    if tool_name == "review_frontend_tool":
        mark_validation_requested()
        mark_validation_result(bool(payload.get("ok")))
        return tool_output

    if tool_name == "validate_changes_tool":
        mark_validation_requested()
        mark_validation_result(bool(payload.get("ok")))
        return tool_output

    return tool_output


class HookManager:
    # 实例化 hook 管理器；主 agent 与子 agent 可使用不同 hook 集合。

    def __init__(
        self,
        *,
        before_llm_hooks: list[BeforeLlmHook] | None = None,
        before_tool_hooks: list[BeforeToolHook] | None = None,
        after_tool_hooks: list[AfterToolHook] | None = None,
        before_exit_hooks: list[BeforeExitHook] | None = None,
    ) -> None:
        self.before_llm_hooks = before_llm_hooks if before_llm_hooks is not None else [
            _validation_before_llm_hook,
            _noop_before_llm_hook,
        ]
        self.before_tool_hooks = before_tool_hooks if before_tool_hooks is not None else [
            _permission_before_tool_hook,
        ]
        self.after_tool_hooks = after_tool_hooks if after_tool_hooks is not None else [
            _artifact_validation_after_tool_hook,
            _validation_state_after_tool_hook,
            _noop_after_tool_hook,
        ]
        self.before_exit_hooks = before_exit_hooks if before_exit_hooks is not None else [
            _memory_before_exit_hook,
            _noop_before_exit_hook,
        ]

    def run_before_llm_hooks(self, payload: dict[str, Any]) -> HookResult:
        for hook in self.before_llm_hooks:
            is_allowed, message = hook(payload)
            if not is_allowed:
                return False, message
        return True, None

    def run_before_tool_hooks(self, tool_name: str, tool_args: dict[str, Any]) -> HookResult:
        for hook in self.before_tool_hooks:
            is_allowed, message = hook(tool_name, tool_args)
            if not is_allowed:
                return False, message
        return True, None

    def run_after_tool_hooks(self, tool_name: str, tool_args: dict[str, Any], tool_output: str) -> str:
        current_output = tool_output
        for hook in self.after_tool_hooks:
            current_output = hook(tool_name, tool_args, current_output)
        return current_output

    def run_before_exit_hooks(self, messages: list[dict[str, Any]]) -> None:
        for hook in self.before_exit_hooks:
            hook(messages)


_DEFAULT_HOOK_MANAGER = HookManager()


def run_before_llm_hooks(payload: dict[str, Any]) -> HookResult:
    return _DEFAULT_HOOK_MANAGER.run_before_llm_hooks(payload)


def run_before_tool_hooks(tool_name: str, tool_args: dict[str, Any]) -> HookResult:
    return _DEFAULT_HOOK_MANAGER.run_before_tool_hooks(tool_name, tool_args)


def run_after_tool_hooks(tool_name: str, tool_args: dict[str, Any], tool_output: str) -> str:
    return _DEFAULT_HOOK_MANAGER.run_after_tool_hooks(tool_name, tool_args, tool_output)


def run_before_exit_hooks(messages: list[dict[str, Any]]) -> None:
    _DEFAULT_HOOK_MANAGER.run_before_exit_hooks(messages)
