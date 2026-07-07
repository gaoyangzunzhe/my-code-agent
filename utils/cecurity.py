from __future__ import annotations

import os
import re
from pathlib import Path

from utils.cli_input import prompt_input
from utils.cli_style import red_text, yellow_text


WORKSPACE_ENV_NAME = "WORKSPACE_DIR"
READ_ONLY_OPERATIONS = {"read", "search"}
WRITE_OPERATIONS = {"write", "edit"}
DANGEROUS_RETRY_BLOCK_THRESHOLD = 2
PATH_LIKE_TOKEN_PATTERN = re.compile(r"[a-zA-Z]:\\|[\\/]")
HIGH_RISK_TARGET_NAMES = {"venv", ".venv", "env", "node_modules", "dist", "build"}

WINDOWS_ABSOLUTELY_FORBIDDEN_COMMAND_PATTERNS = [
    r"(^|\s)format(\.com)?\b",
    r"(^|\s)diskpart\b",
    r"(^|\s)bcdedit\b",
    r"(^|\s)cipher\s+/w\b",
    r"(^|\s)shutdown\b",
    r"(^|\s)powershell(\.exe)?\s+.*remove-item\s+.*-recurse\s+.*-force\s+[a-z]:\\?$",
    r"(^|\s)del\s+/f\s+/s\s+/q\s+[a-z]:\\?$",
    r"(^|\s)rmdir\s+/s\s+/q\s+[a-z]:\\?$",
    r"(^|\s)rd\s+/s\s+/q\s+[a-z]:\\?$",
    r"(^|\s)reg\s+delete\s+hkey_local_machine\\(sam|security|system)\b",
    r"(^|\s)reg\s+delete\s+hklm\\(sam|security|system)\b",
]
LINUX_ABSOLUTELY_FORBIDDEN_COMMAND_PATTERNS = [
    r"(^|\s)rm\s+-rf\s+/$",
    r"(^|\s)rm\s+-rf\s+~/?$",
    r"(^|\s)rm\s+-rf\s+--no-preserve-root\s+/$",
    r"(^|\s)mkfs(\.[a-z0-9]+)?\b",
    r"(^|\s)fdisk\b",
    r"(^|\s)parted\b",
    r"(^|\s)dd\s+.*\sof=/dev/",
    r"(^|\s)shutdown\b",
    r"(^|\s)reboot\b",
    r"(^|\s)halt\b",
    r"(^|\s)init\s+[06]\b",
    r"(^|\s)poweroff\b",
    r":\(\)\s*\{\s*:\|:&\s*\};:",
]
ABSOLUTELY_FORBIDDEN_COMMAND_PATTERNS = (
    WINDOWS_ABSOLUTELY_FORBIDDEN_COMMAND_PATTERNS
    + LINUX_ABSOLUTELY_FORBIDDEN_COMMAND_PATTERNS
)
RETRY_GUARDED_COMMAND_PATTERNS = [
    r"(^|\s)rm\b",
    r"(^|\s)del\b",
    r"(^|\s)erase\b",
    r"(^|\s)rmdir\b",
    r"(^|\s)rd\b",
    r"(^|\s)takeown\b",
    r"(^|\s)icacls\b",
    r"(^|\s)chmod\b",
    r"(^|\s)chown\b",
]
CONFIRMATION_REQUIRED_COMMAND_PATTERNS = [
    r"(^|\s)rm\b",
    r"(^|\s)del\b",
    r"(^|\s)erase\b",
    r"(^|\s)rmdir\b",
    r"(^|\s)rd\b",
    r"(^|\s)mv\b",
    r"(^|\s)move-item\b",
    r"(^|\s)ren\b",
    r"(^|\s)rename-item\b",
    r"(^|\s)cp\b",
    r"(^|\s)copy\b",
    r"(^|\s)copy-item\b",
    r"(^|\s)chmod\b",
    r"(^|\s)chown\b",
    r"(^|\s)takeown\b",
    r"(^|\s)icacls\b",
    r"(^|\s)git\s+reset\b",
    r"(^|\s)git\s+clean\b",
    r"(^|\s)git\s+checkout\s+--\b",
    r"(^|\s)(apt|apt-get|yum|dnf|pacman)\s+(install|remove|update|upgrade)\b",
    r"(^|\s)(npm|pnpm|yarn)\s+(install|remove|uninstall|update|upgrade|add)\b",
    r"(^|\s)(systemctl|service)\s+(stop|restart|disable)\b",
    r"(^|\s)docker\s+(rm|rmi|stop|kill)\b",
    r"(^|\s)kubectl\s+(delete|apply|replace|scale|rollout)\b",
    r"(^|\s)sed\s+-i\b",
    r"(^|\s)(set-content|add-content|out-file)\b",
]

_workspace_root: Path | None = None
_working_directory: Path | None = None
_dangerous_retry_state = {
    "target": None,
    "count": 0,
}


def set_workspace_root(workspace_root: str | Path | None) -> Path:
    global _workspace_root, _working_directory

    if workspace_root is None:
        _workspace_root = None
        _working_directory = None
        return get_workspace_root()

    resolved_root = Path(workspace_root).expanduser().resolve(strict=False)
    if not resolved_root.exists():
        raise ValueError("workspace_not_found")
    if not resolved_root.is_dir():
        raise ValueError("workspace_not_directory")

    _workspace_root = resolved_root
    _working_directory = resolved_root
    return _workspace_root


def get_workspace_root() -> Path:
    if _workspace_root is not None:
        return _workspace_root

    configured_root = os.getenv(WORKSPACE_ENV_NAME)
    if configured_root:
        return set_workspace_root(configured_root)

    return Path.cwd().resolve()


def set_working_directory(target_path: str | Path | None) -> Path:
    global _working_directory

    if target_path is None:
        _working_directory = get_workspace_root().resolve()
        return _working_directory

    workspace_root = get_workspace_root().resolve()
    candidate_path = Path(target_path).expanduser()
    if not candidate_path.is_absolute():
        candidate_path = workspace_root / candidate_path

    resolved_path = candidate_path.resolve(strict=False)
    if not resolved_path.exists():
        raise ValueError("working_directory_not_found")
    if not resolved_path.is_dir():
        raise ValueError("working_directory_not_directory")

    try:
        resolved_path.relative_to(workspace_root)
    except ValueError as exc:
        raise ValueError("working_directory_outside_workspace") from exc

    _working_directory = resolved_path
    return _working_directory


def get_working_directory() -> Path:
    if _working_directory is not None:
        return _working_directory

    return get_workspace_root().resolve()


def resolve_path(target_path: str | Path) -> Path:
    working_directory = get_working_directory().resolve()
    candidate_path = Path(target_path)

    if candidate_path.is_absolute():
        return candidate_path.expanduser().resolve(strict=False)

    return (working_directory / candidate_path).resolve(strict=False)


def resolve_safe_path(target_path: str) -> Path:
    workspace_root = get_workspace_root().resolve()
    resolved_path = resolve_path(target_path)

    try:
        resolved_path.relative_to(workspace_root)
    except ValueError as exc:
        raise ValueError("path_outside_workspace") from exc

    return resolved_path


def is_path_safe(target_path: str) -> bool:
    try:
        resolve_safe_path(target_path)
    except ValueError:
        return False
    return True


def is_path_in_workspace(target_path: str | Path) -> bool:
    workspace_root = get_workspace_root().resolve()
    resolved_path = resolve_path(target_path)

    try:
        resolved_path.relative_to(workspace_root)
    except ValueError:
        return False

    return True


def format_display_path(target_path: str | Path) -> str:
    workspace_root = get_workspace_root().resolve()
    resolved_path = resolve_path(target_path)

    try:
        return str(resolved_path.relative_to(workspace_root))
    except ValueError:
        return str(resolved_path)


def reset_dangerous_command_retry_state() -> None:
    _dangerous_retry_state["target"] = None
    _dangerous_retry_state["count"] = 0


def request_user_confirmation(message: str) -> bool:
    print(yellow_text(message))

    while True:
        answer = prompt_input("[y/n]> ").strip().lower()
        if answer == "y":
            return True
        if answer == "n":
            return False
        print(yellow_text("请输入 y 或 n。"))


def _match_command_pattern(command: str, patterns: list[str]) -> str | None:
    normalized_command = command.strip().lower()
    for pattern in patterns:
        if re.search(pattern, normalized_command):
            return pattern
    return None


def _split_command_tokens(command: str) -> list[str]:
    normalized_command = re.sub(r"[&|;()]", " ", command)
    return [token.strip("\"'") for token in normalized_command.split() if token.strip("\"'")]


def _extract_risky_command_target(command: str) -> str:
    tokens = _split_command_tokens(command)
    path_like_tokens: list[str] = []

    for token in tokens:
        lowered_token = token.lower().rstrip("\\/")
        if lowered_token in HIGH_RISK_TARGET_NAMES:
            return lowered_token

        if not PATH_LIKE_TOKEN_PATTERN.search(token):
            continue

        path_like_tokens.append(lowered_token)
        path_parts = [part for part in re.split(r"[\\/]+", lowered_token) if part]
        for part in reversed(path_parts):
            if part in HIGH_RISK_TARGET_NAMES:
                return part

    if not path_like_tokens:
        return "__unknown_target__"

    return path_like_tokens[-1]


def _check_dangerous_retry_guard(command: str) -> tuple[bool, str | None, str | None]:
    guarded_pattern = _match_command_pattern(command, RETRY_GUARDED_COMMAND_PATTERNS)
    if guarded_pattern is None:
        return True, None, None

    target = _extract_risky_command_target(command)
    if _dangerous_retry_state["target"] == target:
        _dangerous_retry_state["count"] += 1
    else:
        _dangerous_retry_state["target"] = target
        _dangerous_retry_state["count"] = 1

    if _dangerous_retry_state["count"] <= DANGEROUS_RETRY_BLOCK_THRESHOLD:
        return True, None, None

    print(
        red_text(
            "security> 已熔断连续危险重试，请先停下来向用户说明情况，而不是继续尝试破坏性命令。"
        )
    )
    return (
        False,
        "dangerous_retry_blocked",
        (
            "检测到同一目标上的连续危险命令重试。请停止继续尝试删除、接管权限或强制修改，"
            "先向用户说明失败原因和当前状态，再等待新的明确指示。"
        ),
    )


def validate_command_security(command: str) -> tuple[bool, str | None, str | None]:
    blocked_pattern = _match_command_pattern(command, ABSOLUTELY_FORBIDDEN_COMMAND_PATTERNS)
    if blocked_pattern is not None:
        print(red_text(f"security> 已拦截危险命令: {command}"))
        return (
            False,
            "dangerous_command_blocked",
            "命令命中了绝对禁止执行的危险命令规则。",
        )

    risky_pattern = _match_command_pattern(command, CONFIRMATION_REQUIRED_COMMAND_PATTERNS)
    if risky_pattern is None:
        return True, None, None

    is_allowed, error_code, error_message = _check_dangerous_retry_guard(command)
    if not is_allowed:
        return False, error_code, error_message

    confirmed = request_user_confirmation(
        f"检测到有风险的命令，是否继续执行？\n命令: {command}"
    )
    if not confirmed:
        print(yellow_text("security> 用户拒绝执行该高风险命令。"))
        return False, "user_denied", "用户拒绝执行高风险命令。"

    return True, None, None


def validate_file_operation(
    target_path: str | Path, operation: str
) -> tuple[bool, str | None, str | None]:
    if operation in READ_ONLY_OPERATIONS:
        return True, None, None

    if operation not in WRITE_OPERATIONS:
        return False, "unsupported_operation", "不支持的文件操作类型。"

    if is_path_in_workspace(target_path):
        return True, None, None

    display_path = format_display_path(target_path)
    confirmed = request_user_confirmation(
        f"目标文件位于工作区外，是否继续{operation}操作？\n路径: {display_path}"
    )
    if not confirmed:
        print(yellow_text("security> 用户拒绝执行工作区外写操作。"))
        return False, "user_denied", "用户拒绝执行工作区外写操作。"

    return True, None, None
