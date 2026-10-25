from __future__ import annotations

from pathlib import Path
from typing import Any


SKILL_FILE_NAME = "SKILL.md"


def get_builtin_skills_root() -> Path:
    return Path(__file__).resolve().parent / "builtins"


def get_user_skill_dirs() -> list[Path]:
    """用户通过 AgentConfig.skill_dirs 显式配置的 skill 目录。"""

    from harness.runtime.context import get_runtime_context

    return [Path(directory) for directory in get_runtime_context().skill_dirs]


def get_skills_root() -> Path:
    # 兼容旧调用：返回内置 skill 根目录。
    return get_builtin_skills_root()


def _parse_skill_file(skill_file_path: Path) -> dict[str, Any] | None:
    content = skill_file_path.read_text(encoding="utf-8")
    lines = content.splitlines()
    if not lines or lines[0].strip() != "---":
        return None

    frontmatter_lines: list[str] = []
    body_start_index = -1

    for index in range(1, len(lines)):
        if lines[index].strip() == "---":
            body_start_index = index + 1
            break
        frontmatter_lines.append(lines[index])

    if body_start_index == -1:
        return None

    metadata: dict[str, str] = {}
    for line in frontmatter_lines:
        if ":" not in line:
            continue
        key, value = line.split(":", 1)
        metadata[key.strip()] = value.strip()

    body = "\n".join(lines[body_start_index:]).strip()
    if not metadata.get("name"):
        return None

    return {
        "name": metadata["name"],
        "description": metadata.get("description", ""),
        "content": body,
    }


def _iter_skill_dirs() -> list[Path]:
    roots = [*get_user_skill_dirs(), get_builtin_skills_root()]
    seen: set[str] = set()
    ordered: list[Path] = []
    for root in roots:
        if not root.exists() or not root.is_dir():
            continue
        for skill_dir in sorted(path for path in root.iterdir() if path.is_dir()):
            key = skill_dir.name.lower()
            if key in seen:
                continue
            seen.add(key)
            ordered.append(skill_dir)
    return ordered


def scan_skills() -> list[dict[str, Any]]:
    skills: list[dict[str, Any]] = []
    for skill_dir in _iter_skill_dirs():
        skill_file_path = skill_dir / SKILL_FILE_NAME
        if not skill_file_path.exists():
            continue

        parsed_skill = _parse_skill_file(skill_file_path)
        if parsed_skill is None:
            continue

        skills.append(
            {
                "name": parsed_skill["name"],
                "directory": skill_dir.name,
                "description": parsed_skill["description"],
                "content": parsed_skill["content"],
                "skill_path": str(skill_file_path),
            }
        )

    return skills


def list_skill() -> list[dict[str, str]]:
    return [
        {
            "name": skill["name"],
            "description": skill["description"],
        }
        for skill in scan_skills()
    ]


def list_skill_directories() -> list[str]:
    return [skill["directory"] for skill in scan_skills()]


def load_skill(skill_name: str) -> dict[str, Any]:
    normalized_name = skill_name.strip().lower()
    for skill in scan_skills():
        if skill["directory"].lower() == normalized_name or skill["name"].lower() == normalized_name:
            return skill
    raise ValueError("skill_not_found")
