from __future__ import annotations

from pathlib import Path

from harness.protocol.events import emit_event
from harness.runtime.context import get_runtime_context
from harness.security import commands
from harness.security.confirmation import (
    ConfirmationRequest,
    has_confirmation_handler,
    request_confirmation,
)
from harness.security.workspace import (
    format_display_path,
    is_path_in_workspace,
)

READ_ONLY_OPERATIONS = {"read", "search"}
WRITE_OPERATIONS = {"write", "edit"}
READ_ONLY_RULE_FILE_NAMES = {"agent.md", "agents.md"}


def _deny_unavailable(reason: str, command: str | None = None) -> tuple[bool, str, str]:
    return _deny(
        "confirmation_unavailable",
        "宿主未配置确认处理器，涉及确认的操作已按拒绝处理。",
        reason=reason,
        command=command,
    )


def reset_dangerous_command_retry_state() -> None:
    runtime_context = get_runtime_context()
    runtime_context.dangerous_retry_target = None
    runtime_context.dangerous_retry_count = 0


def _deny(
    code: str,
    message: str,
    *,
    reason: str,
    command: str | None = None,
) -> tuple[bool, str, str]:
    emit_event(
        "security_decision",
        payload={
            "allowed": False,
            "code": code,
            "reason": reason,
            "message": message,
            "command": command,
        },
    )
    return False, code, message


def _check_dangerous_retry_guard(command: str) -> tuple[bool, str | None, str | None]:
    runtime_context = get_runtime_context()
    if not commands.is_retry_guarded(command):
        return True, None, None

    target = commands.extract_risky_command_target(command)
    if runtime_context.dangerous_retry_target == target:
        runtime_context.dangerous_retry_count += 1
    else:
        runtime_context.dangerous_retry_target = target
        runtime_context.dangerous_retry_count = 1

    if runtime_context.dangerous_retry_count <= commands.DANGEROUS_RETRY_BLOCK_THRESHOLD:
        return True, None, None

    return (
        False,
        "dangerous_retry_blocked",
        "检测到同一目标上的连续危险命令重试。请停止继续尝试删除、接管权限或强制修改，先向用户说明失败原因和当前状态，再等待新的明确指示。",
    )


def validate_command_security(command: str) -> tuple[bool, str | None, str | None]:
    normalized_command = command.strip().lower()
    if any(file_name in normalized_command for file_name in READ_ONLY_RULE_FILE_NAMES):
        if commands.is_read_only_rule_write(command):
            return _deny(
                "read_only_instruction_file",
                "项目指令文件只能读取，不能修改。",
                reason="instruction_file_write",
                command=command,
            )

        # 命中写模式之外但无法识别为纯查看命令的（如 python -c、node -e），
        # 无法靠正则排除写意图，改为要求用户确认。
        if not commands.is_read_only_view_command(command):
            if not has_confirmation_handler():
                return _deny_unavailable("instruction_file_command", command)
            confirmed = request_confirmation(
                ConfirmationRequest(
                    reason="instruction_file_command",
                    message="命令涉及项目指令文件（只读保护），且无法识别为纯查看命令，是否仍要执行？",
                    command=command,
                )
            )
            if not confirmed:
                return _deny(
                    "user_denied",
                    "用户拒绝执行涉及项目指令文件的命令。",
                    reason="instruction_file_command",
                    command=command,
                )

    if commands.is_absolute_forbidden(command):
        return _deny(
            "dangerous_command_blocked",
            "命令命中了绝对禁止执行的危险命令规则。",
            reason="dangerous_command",
            command=command,
        )

    if not commands.requires_confirmation(command):
        return True, None, None

    is_allowed, error_code, error_message = _check_dangerous_retry_guard(command)
    if not is_allowed:
        return _deny(
            error_code or "dangerous_retry_blocked",
            error_message or "连续危险命令重试已被熔断。",
            reason="dangerous_retry",
            command=command,
        )

    if not has_confirmation_handler():
        return _deny_unavailable("risky_command", command)

    confirmed = request_confirmation(
        ConfirmationRequest(
            reason="risky_command",
            message="检测到有风险的命令，是否继续执行？",
            command=command,
        )
    )
    if not confirmed:
        return _deny(
            "user_denied",
            "用户拒绝执行高风险命令。",
            reason="risky_command",
            command=command,
        )

    return True, None, None


def validate_file_operation(
    target_path: str | Path, operation: str
) -> tuple[bool, str | None, str | None]:
    file_name = Path(target_path).name.lower()
    if file_name in READ_ONLY_RULE_FILE_NAMES and operation not in READ_ONLY_OPERATIONS:
        return _deny(
            "read_only_instruction_file",
            "项目指令文件只能读取，不能修改。",
            reason="instruction_file_write",
        )

    if operation in READ_ONLY_OPERATIONS:
        return True, None, None

    if operation not in WRITE_OPERATIONS:
        return False, "unsupported_operation", "不支持的文件操作类型。"

    if is_path_in_workspace(target_path):
        return True, None, None

    if not has_confirmation_handler():
        return _deny(
            "confirmation_unavailable",
            "宿主未配置确认处理器，涉及确认的操作已按拒绝处理。",
            reason="workspace_external_write",
        )

    display_path = format_display_path(target_path)
    confirmed = request_confirmation(
        ConfirmationRequest(
            reason="workspace_external_write",
            message=f"目标文件位于工作区外，是否继续{operation}操作？",
            path=display_path,
            operation=operation,
        )
    )
    if not confirmed:
        return _deny(
            "user_denied",
            "用户拒绝执行工作区外写操作。",
            reason="workspace_external_write",
        )

    return True, None, None
