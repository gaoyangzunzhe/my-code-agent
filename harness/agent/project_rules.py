from __future__ import annotations

from pathlib import Path

from harness.security import get_working_directory, get_workspace_root


RULE_FILE_NAMES = ("AGENT.md", "AGENTS.md")


def _iter_rule_directories() -> list[Path]:
    workspace_root = get_workspace_root().resolve()
    working_directory = get_working_directory().resolve()

    try:
        relative_path = working_directory.relative_to(workspace_root)
    except ValueError:
        return [workspace_root]

    directories = [workspace_root]
    current = workspace_root
    for part in relative_path.parts:
        current = current / part
        directories.append(current)
    return directories


def find_project_rule_files() -> list[Path]:
    rule_files: list[Path] = []
    seen: set[str] = set()

    for directory in _iter_rule_directories():
        for file_name in RULE_FILE_NAMES:
            candidate = directory / file_name
            if not candidate.exists() or not candidate.is_file():
                continue

            resolved = str(candidate.resolve(strict=False))
            if resolved in seen:
                continue

            seen.add(resolved)
            rule_files.append(candidate)

    return rule_files


def build_project_rules_section() -> str:
    rule_files = find_project_rule_files()
    if not rule_files:
        return ""

    lines = [
        "项目指令文件:",
        "- 以下文件是只读规则文件，agent 只能读取，不能修改：",
    ]

    for rule_file in rule_files:
        lines.append(f"  - {rule_file}")

    for rule_file in rule_files:
        try:
            content = rule_file.read_text(encoding="utf-8").strip()
        except OSError:
            content = ""

        lines.extend(
            [
                "",
                f"来自 {rule_file}:",
                content or "(空)",
            ]
        )

    return "\n".join(lines)
