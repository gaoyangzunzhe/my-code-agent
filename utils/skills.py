from __future__ import annotations

from pathlib import Path
from typing import Any


SKILLS_DIR_NAME = "skills"
SKILL_FILE_NAME = "SKILL.md"


def get_skills_root() -> Path:
    return Path(__file__).resolve().parent.parent / SKILLS_DIR_NAME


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


def scan_skills() -> list[dict[str, Any]]:
    skills_root = get_skills_root()
    if not skills_root.exists():
        return []

    skills: list[dict[str, Any]] = []
    for skill_dir in sorted(path for path in skills_root.iterdir() if path.is_dir()):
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
