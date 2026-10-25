from __future__ import annotations

import re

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
    r"(^|\s)remove-item\b.*(-recurse\b|-r\b).*[a-z]:\\?$",
    r"(^|\s)ri\b.*(-recurse\b|-r\b).*[a-z]:\\?$",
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
    r"(^|\s)remove-item\b",
    r"(^|\s)remove-childitem\b",
    r"(^|\s)ri\b",
    r"(^|\s)clear-content\b",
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
    r"(^|\s)remove-item\b",
    r"(^|\s)remove-childitem\b",
    r"(^|\s)ri\b",
    r"(^|\s)clear-content\b",
]

READ_ONLY_RULE_FILE_WRITE_PATTERNS = [
    r">\s*[^&|;]*\b(agent|agents)\.md\b",
    r">>\s*[^&|;]*\b(agent|agents)\.md\b",
    r"(^|\s)set-content\b.*\b(agent|agents)\.md\b",
    r"(^|\s)add-content\b.*\b(agent|agents)\.md\b",
    r"(^|\s)out-file\b.*\b(agent|agents)\.md\b",
    r"(^|\s)copy\b.*\b(agent|agents)\.md\b",
    r"(^|\s)copy-item\b.*\b(agent|agents)\.md\b",
    r"(^|\s)move\b.*\b(agent|agents)\.md\b",
    r"(^|\s)move-item\b.*\b(agent|agents)\.md\b",
    r"(^|\s)rename-item\b.*\b(agent|agents)\.md\b",
    r"(^|\s)ren\b.*\b(agent|agents)\.md\b",
    r"(^|\s)del\b.*\b(agent|agents)\.md\b",
    r"(^|\s)erase\b.*\b(agent|agents)\.md\b",
    r"(^|\s)rm\b.*\b(agent|agents)\.md\b",
    r"(^|\s)rmdir\b.*\b(agent|agents)\.md\b",
    r"(^|\s)rd\b.*\b(agent|agents)\.md\b",
    r"(^|\s)sed\s+-i\b.*\b(agent|agents)\.md\b",
]
# 涉及指令文件时，只有命中这些"纯查看"命令才放行，其余一律要求用户确认，
# 防止 python -c "open('agent.md','w')..." 这类命令绕过上面的写模式正则。
READ_ONLY_VIEW_COMMAND_PATTERNS = [
    r"(^|\s)(cat|type|more|less|head|tail|grep|rg|findstr|select-string|get-content|gc|ls|dir|gci)\b",
    r"git\s+(show|log|grep|status|diff|blame)\b",
]


def match_command_pattern(command: str, patterns: list[str]) -> str | None:
    normalized_command = command.strip().lower()
    for pattern in patterns:
        if re.search(pattern, normalized_command):
            return pattern
    return None


def split_command_tokens(command: str) -> list[str]:
    normalized_command = re.sub(r"[&|;()]", " ", command)
    return [
        token.strip("\"'")
        for token in normalized_command.split()
        if token.strip("\"'")
    ]


def extract_risky_command_target(command: str) -> str:
    tokens = split_command_tokens(command)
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


def is_absolute_forbidden(command: str) -> bool:
    return match_command_pattern(command, ABSOLUTELY_FORBIDDEN_COMMAND_PATTERNS) is not None


def is_read_only_rule_write(command: str) -> bool:
    return match_command_pattern(command, READ_ONLY_RULE_FILE_WRITE_PATTERNS) is not None


def is_read_only_view_command(command: str) -> bool:
    return match_command_pattern(command, READ_ONLY_VIEW_COMMAND_PATTERNS) is not None


def requires_confirmation(command: str) -> bool:
    return match_command_pattern(command, CONFIRMATION_REQUIRED_COMMAND_PATTERNS) is not None


def is_retry_guarded(command: str) -> bool:
    return match_command_pattern(command, RETRY_GUARDED_COMMAND_PATTERNS) is not None
