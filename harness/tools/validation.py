from __future__ import annotations

import json
import shutil
import subprocess
import tomllib
from pathlib import Path
from typing import Any

from harness.tools.base import tool

from harness.protocol.tools import build_tool_success
from harness.schema.validation_schema import (
    ValidateChangesInputSchema,
    ValidateChangesResponseSchema,
)
from harness.tools.command import _build_command
from harness.tools.frontend import review_frontend_tool
from harness.security import format_display_path, get_working_directory, resolve_path
from harness.runtime.validation import get_modified_files


FRONTEND_EXTENSIONS = {".html", ".css", ".js", ".jsx", ".ts", ".tsx", ".vue"}
PYTHON_EXTENSIONS = {".py"}
JSON_EXTENSIONS = {".json"}
TOML_EXTENSIONS = {".toml"}
YAML_EXTENSIONS = {".yml", ".yaml"}
SHELL_EXTENSIONS = {".sh", ".bash"}
POWERSHELL_EXTENSIONS = {".ps1", ".psm1"}
PACKAGE_JSON_FILENAMES = {"package.json"}
TEXT_CONFIG_FILENAMES = {
    "requirements.txt",
    "package-lock.json",
    "pnpm-lock.yaml",
    "yarn.lock",
}
PROJECT_COMMAND_TIMEOUT_SECONDS = 30
NODE_SCRIPT_PRIORITY = ["check", "typecheck", "build", "lint"]
CHECK_PRIORITY = {
    "python_syntax": 10,
    "json_syntax": 10,
    "toml_syntax": 10,
    "yaml_shape": 10,
    "markdown_structure": 10,
    "shell_shape": 10,
    "powershell_shape": 10,
    "text_config_sanity": 10,
    "frontend_review": 20,
    "python_project_command": 30,
    "node_project_command": 30,
    "manual_review": 40,
}


def _load_json(path: Path) -> tuple[bool, str | None]:
    try:
        json.loads(path.read_text(encoding="utf-8"))
    except Exception as exc:
        return False, str(exc)
    return True, None


def _load_toml(path: Path) -> tuple[bool, str | None]:
    try:
        tomllib.loads(path.read_text(encoding="utf-8"))
    except Exception as exc:
        return False, str(exc)
    return True, None


def _validate_python_file(path: Path) -> tuple[bool, str | None]:
    try:
        compile(path.read_text(encoding="utf-8"), str(path), "exec")
    except SyntaxError as exc:
        return False, str(exc)
    return True, None


def _validate_yaml_like_file(path: Path) -> tuple[bool, str | None]:
    content = path.read_text(encoding="utf-8")
    for index, raw_line in enumerate(content.splitlines(), start=1):
        line = raw_line.rstrip()
        stripped_line = line.strip()
        if not stripped_line or stripped_line.startswith("#"):
            continue
        if "\t" in line[: len(line) - len(line.lstrip(" \t"))]:
            return False, f"Tab indentation detected at line {index}."
        if ":" not in stripped_line and not stripped_line.startswith("- "):
            return (
                False,
                f"Line {index} does not look like valid YAML key/value or list syntax: {stripped_line}",
            )
    return True, None


def _validate_line_based_text_file(path: Path) -> tuple[bool, str | None]:
    content = path.read_text(encoding="utf-8")
    if "\x00" in content:
        return False, "Unexpected NUL byte detected."
    return True, None


def _validate_markdown_file(path: Path) -> tuple[bool, str | None]:
    content = path.read_text(encoding="utf-8")
    fence_count = content.count("```")
    if fence_count % 2 != 0:
        return False, "Unbalanced fenced code blocks detected."
    return True, None


def _validate_shell_file(path: Path) -> tuple[bool, str | None]:
    content = path.read_text(encoding="utf-8")
    if not content.strip():
        return False, "Shell script is empty."
    if content.count('"') % 2 != 0:
        return False, 'Possible unmatched double quote detected.'
    if content.count("'") % 2 != 0:
        return False, "Possible unmatched single quote detected."
    return True, None


def _validate_powershell_file(path: Path) -> tuple[bool, str | None]:
    content = path.read_text(encoding="utf-8")
    if not content.strip():
        return False, "PowerShell script is empty."
    if content.count("{") != content.count("}"):
        return False, "Unbalanced braces detected."
    if content.count("(") != content.count(")"):
        return False, "Unbalanced parentheses detected."
    return True, None


def _guess_frontend_entry_file(
    modified_paths: list[Path],
    entry_file: str | None,
) -> str | None:
    if entry_file:
        return format_display_path(resolve_path(entry_file))

    for path in modified_paths:
        if path.suffix.lower() == ".html":
            return format_display_path(path)

    working_directory = get_working_directory()
    default_entry = working_directory / "index.html"
    if default_entry.exists() and default_entry.is_file():
        return format_display_path(default_entry)

    first_index = next(working_directory.rglob("index.html"), None)
    if first_index is not None and first_index.is_file():
        return format_display_path(first_index)

    return None


def _build_check(
    name: str,
    ok: bool,
    files: list[str],
    message: str,
    *,
    status: str | None = None,
    command: str | None = None,
) -> dict[str, Any]:
    payload = {
        "name": name,
        "ok": ok,
        "files": files,
        "message": message,
        "status": status or ("passed" if ok else "failed"),
    }
    if command:
        payload["command"] = command
    return payload


def _build_skipped_check(
    name: str,
    files: list[str],
    message: str,
    *,
    command: str | None = None,
) -> dict[str, Any]:
    return _build_check(
        name,
        True,
        files,
        message,
        status="skipped",
        command=command,
    )


def _get_check_category(check_name: str) -> str:
    if check_name.endswith("_syntax") or check_name.endswith("_shape"):
        return "file_validation"
    if check_name == "markdown_structure":
        return "file_validation"
    if check_name == "text_config_sanity":
        return "config_validation"
    if check_name == "frontend_review":
        return "frontend_review"
    if check_name.endswith("_project_command"):
        return "project_command"
    return "manual_review"


def _build_structured_check(check: dict[str, Any]) -> dict[str, Any]:
    message = str(check.get("message", "")).strip()
    first_line = message.splitlines()[0] if message else ""
    payload = {
        "name": check.get("name"),
        "category": _get_check_category(str(check.get("name", ""))),
        "status": check.get("status"),
        "files": check.get("files", []),
        "message": message,
        "headline": first_line,
    }
    command = check.get("command")
    if command:
        payload["command"] = command
    return payload


def _split_checks_by_status(
    checks: list[dict[str, Any]],
) -> tuple[list[dict[str, Any]], list[dict[str, Any]], list[dict[str, Any]]]:
    passed_checks: list[dict[str, Any]] = []
    failed_checks: list[dict[str, Any]] = []
    skipped_checks: list[dict[str, Any]] = []

    for check in checks:
        status = str(check.get("status", ""))
        if status == "failed":
            failed_checks.append(_build_structured_check(check))
        elif status == "skipped":
            skipped_checks.append(_build_structured_check(check))
        else:
            passed_checks.append(_build_structured_check(check))

    return passed_checks, failed_checks, skipped_checks


def _select_primary_failure(
    failed_checks: list[dict[str, Any]],
) -> dict[str, Any] | None:
    if not failed_checks:
        return None

    return min(
        failed_checks,
        key=lambda check: (
            CHECK_PRIORITY.get(str(check.get("name", "")), 999),
            str(check.get("name", "")),
        ),
    )


def _build_next_actions(
    primary_failure: dict[str, Any] | None,
    skipped_checks: list[dict[str, Any]],
) -> list[str]:
    actions: list[str] = []
    if primary_failure is not None:
        category = str(primary_failure.get("category", ""))
        files = primary_failure.get("files", [])
        file_hint = ", ".join(str(file_path) for file_path in files[:3]) if files else ""

        if category == "file_validation":
            actions.append(
                f"先修复文件级校验失败项{f'：{file_hint}' if file_hint else ''}，再重新运行 validate_changes_tool。"
            )
        elif category == "frontend_review":
            actions.append(
                "先根据 frontend_review 的 issues 修复前端资源、结构或语法问题，再重新运行 validate_changes_tool。"
            )
        elif category == "project_command":
            command = primary_failure.get("command")
            if command:
                actions.append(
                    f"先修复导致项目级命令失败的问题，再重新运行命令 `{command}` 或直接重新调用 validate_changes_tool。"
                )
            else:
                actions.append("先修复项目级验证失败的问题，再重新运行 validate_changes_tool。")
        else:
            actions.append("先处理主要失败项，再重新运行 validate_changes_tool。")

    if skipped_checks:
        skipped_names = ", ".join(str(check.get("name", "")) for check in skipped_checks[:3])
        actions.append(
            f"注意有跳过的验证项（{skipped_names}）；如果这些检查对当前任务重要，需要手动补充验证。"
        )

    return actions


def _append_file_check_results(
    checks: list[dict[str, Any]],
    *,
    check_name: str,
    paths: list[Path],
    validator,
    success_message: str,
) -> None:
    if not paths:
        return

    errors: list[str] = []
    for path in paths:
        ok, error_message = validator(path)
        if not ok and error_message:
            errors.append(f"{format_display_path(path)}: {error_message}")

    checks.append(
        _build_check(
            check_name,
            not errors,
            [format_display_path(path) for path in paths],
            success_message if not errors else "\n".join(errors),
        )
    )


def _detect_package_manager(working_directory: Path) -> str | None:
    if (working_directory / "pnpm-lock.yaml").exists():
        return "pnpm"
    if (working_directory / "yarn.lock").exists():
        return "yarn"
    if (working_directory / "package-lock.json").exists() or (
        working_directory / "package.json"
    ).exists():
        return "npm"
    return None


def _build_node_script_command(package_manager: str, script_name: str) -> str:
    if package_manager == "yarn":
        return f"yarn {script_name}"
    if package_manager == "pnpm":
        return f"pnpm {script_name}"
    return f"npm run {script_name}"


def _load_package_json(working_directory: Path) -> dict[str, Any]:
    package_json_path = working_directory / "package.json"
    if not package_json_path.exists():
        return {}
    ok, _ = _load_json(package_json_path)
    if not ok:
        return {}
    return json.loads(package_json_path.read_text(encoding="utf-8"))


def _detect_node_validation_command(
    working_directory: Path,
    modified_paths: list[Path],
) -> tuple[str | None, str]:
    package_json = _load_package_json(working_directory)
    scripts = package_json.get("scripts")
    if not isinstance(scripts, dict):
        return None, "No package.json scripts were found."

    modified_frontend = any(path.suffix.lower() in FRONTEND_EXTENSIONS for path in modified_paths)
    modified_package_json = any(path.name.lower() in PACKAGE_JSON_FILENAMES for path in modified_paths)
    if not modified_frontend and not modified_package_json:
        return None, "Node project command validation was not relevant to the modified files."

    package_manager = _detect_package_manager(working_directory)
    if package_manager is None:
        return None, "No supported Node package manager lockfile or package.json was found."

    if shutil.which(package_manager) is None:
        return None, f"{package_manager} is not available in PATH."

    for script_name in NODE_SCRIPT_PRIORITY:
        script_value = scripts.get(script_name)
        if isinstance(script_value, str) and script_value.strip():
            return (
                _build_node_script_command(package_manager, script_name),
                f"Detected package.json script '{script_name}'.",
            )

    return None, "No preferred Node validation scripts (check/typecheck/build/lint) were found."


def _detect_python_validation_command(
    working_directory: Path,
    modified_paths: list[Path],
) -> tuple[str | None, str]:
    if not any(path.suffix.lower() in PYTHON_EXTENSIONS for path in modified_paths):
        return None, "Python project command validation was not relevant to the modified files."

    has_pytest_signals = any(
        (working_directory / candidate).exists()
        for candidate in ("pytest.ini", "conftest.py", "tox.ini")
    ) or (working_directory / "tests").exists()

    pyproject_path = working_directory / "pyproject.toml"
    if pyproject_path.exists():
        try:
            pyproject_data = tomllib.loads(pyproject_path.read_text(encoding="utf-8"))
        except Exception:
            pyproject_data = {}
        tool_section = pyproject_data.get("tool", {})
        if isinstance(tool_section, dict) and "pytest" in tool_section:
            has_pytest_signals = True
        if isinstance(tool_section, dict) and "pytest.ini_options" in tool_section.get(
            "pytest", {}
        ):
            has_pytest_signals = True

    if not has_pytest_signals:
        return None, "No pytest configuration or tests directory was detected."

    python_candidates = [
        working_directory / ".venv" / "Scripts" / "python.exe",
        working_directory / ".venv" / "bin" / "python",
    ]
    for candidate in python_candidates:
        if candidate.exists():
            return f'"{candidate}" -m pytest -q', "Detected pytest-oriented Python project layout."

    if shutil.which("python") is not None:
        return "python -m pytest -q", "Detected pytest-oriented Python project layout."

    return None, "Python executable was not available for pytest validation."


def _run_project_command(
    command: str,
    *,
    working_directory: Path,
) -> tuple[bool, str]:
    try:
        completed = subprocess.run(
            _build_command(command),
            cwd=working_directory,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=PROJECT_COMMAND_TIMEOUT_SECONDS,
            check=False,
        )
    except subprocess.TimeoutExpired as exc:
        stdout_text = (exc.stdout or "").strip()
        stderr_text = (exc.stderr or "").strip()
        details = "\n".join(part for part in [stdout_text, stderr_text] if part)
        if not details:
            details = f"Command timed out after {PROJECT_COMMAND_TIMEOUT_SECONDS} seconds."
        return False, details
    except Exception as exc:  # pragma: no cover
        return False, str(exc)

    stdout_text = (completed.stdout or "").strip()
    stderr_text = (completed.stderr or "").strip()
    output_text = "\n".join(part for part in [stdout_text, stderr_text] if part)
    if completed.returncode == 0:
        return True, output_text or "Command completed successfully."
    return False, output_text or f"Command exited with code {completed.returncode}."


def _append_project_command_check(
    checks: list[dict[str, Any]],
    *,
    check_name: str,
    files: list[str],
    command: str | None,
    detection_message: str,
    working_directory: Path,
) -> None:
    if command is None:
        checks.append(_build_skipped_check(check_name, files, detection_message))
        return

    ok, message = _run_project_command(command, working_directory=working_directory)
    checks.append(
        _build_check(
            check_name,
            ok,
            files,
            message if message else detection_message,
            command=command,
        )
    )


@tool(args_schema=ValidateChangesInputSchema)
def validate_changes_tool(entry_file: str | None = None) -> str:
    """Validate files modified in the current run and choose suitable checks automatically."""
    modified_file_strings = get_modified_files()
    modified_paths = [resolve_path(file_path) for file_path in modified_file_strings]
    working_directory = get_working_directory()

    if not modified_paths:
        return build_tool_success(
            "validate_changes",
            response_schema=ValidateChangesResponseSchema,
            modified_files=[],
            checks=[],
            passed_checks=[],
            failed_checks=[],
            skipped_checks=[],
            primary_failure=None,
            suggested_next_actions=[],
            summary="No modified files were recorded in the current run.",
        )

    checks: list[dict[str, Any]] = []

    python_files = [
        path for path in modified_paths if path.suffix.lower() in PYTHON_EXTENSIONS
    ]
    _append_file_check_results(
        checks,
        check_name="python_syntax",
        paths=python_files,
        validator=_validate_python_file,
        success_message="Python syntax validation passed.",
    )

    json_files = [path for path in modified_paths if path.suffix.lower() in JSON_EXTENSIONS]
    _append_file_check_results(
        checks,
        check_name="json_syntax",
        paths=json_files,
        validator=_load_json,
        success_message="JSON syntax validation passed.",
    )

    toml_files = [path for path in modified_paths if path.suffix.lower() in TOML_EXTENSIONS]
    _append_file_check_results(
        checks,
        check_name="toml_syntax",
        paths=toml_files,
        validator=_load_toml,
        success_message="TOML syntax validation passed.",
    )

    yaml_files = [path for path in modified_paths if path.suffix.lower() in YAML_EXTENSIONS]
    _append_file_check_results(
        checks,
        check_name="yaml_shape",
        paths=yaml_files,
        validator=_validate_yaml_like_file,
        success_message="YAML-like structure validation passed.",
    )

    markdown_files = [path for path in modified_paths if path.suffix.lower() == ".md"]
    _append_file_check_results(
        checks,
        check_name="markdown_structure",
        paths=markdown_files,
        validator=_validate_markdown_file,
        success_message="Markdown structure validation passed.",
    )

    shell_files = [path for path in modified_paths if path.suffix.lower() in SHELL_EXTENSIONS]
    _append_file_check_results(
        checks,
        check_name="shell_shape",
        paths=shell_files,
        validator=_validate_shell_file,
        success_message="Shell script shape validation passed.",
    )

    powershell_files = [
        path for path in modified_paths if path.suffix.lower() in POWERSHELL_EXTENSIONS
    ]
    _append_file_check_results(
        checks,
        check_name="powershell_shape",
        paths=powershell_files,
        validator=_validate_powershell_file,
        success_message="PowerShell structure validation passed.",
    )

    text_config_files = [
        path for path in modified_paths if path.name.lower() in TEXT_CONFIG_FILENAMES
    ]
    _append_file_check_results(
        checks,
        check_name="text_config_sanity",
        paths=text_config_files,
        validator=_validate_line_based_text_file,
        success_message="Line-based config sanity validation passed.",
    )

    frontend_files = [
        path for path in modified_paths if path.suffix.lower() in FRONTEND_EXTENSIONS
    ]
    if frontend_files:
        frontend_entry = _guess_frontend_entry_file(modified_paths, entry_file)
        if frontend_entry is None:
            checks.append(
                _build_check(
                    "frontend_review",
                    False,
                    [format_display_path(path) for path in frontend_files],
                    "Frontend-like files were modified, but no HTML entry file could be inferred for review_frontend_tool.",
                )
            )
        else:
            frontend_result = json.loads(
                review_frontend_tool.invoke(
                    {
                        "entry_file": frontend_entry,
                        "start_preview": False,
                    }
                )
            )
            frontend_message = frontend_result.get("summary", "")
            if frontend_result.get("issues"):
                frontend_message = "\n".join(frontend_result["issues"])

            checks.append(
                _build_check(
                    "frontend_review",
                    bool(frontend_result.get("ok")),
                    frontend_result.get("checked_files", [frontend_entry]),
                    frontend_message or "Frontend review finished.",
                )
            )

    node_command, node_detection_message = _detect_node_validation_command(
        working_directory,
        modified_paths,
    )
    _append_project_command_check(
        checks,
        check_name="node_project_command",
        files=[format_display_path(path) for path in modified_paths],
        command=node_command,
        detection_message=node_detection_message,
        working_directory=working_directory,
    )

    python_command, python_detection_message = _detect_python_validation_command(
        working_directory,
        modified_paths,
    )
    _append_project_command_check(
        checks,
        check_name="python_project_command",
        files=[format_display_path(path) for path in modified_paths],
        command=python_command,
        detection_message=python_detection_message,
        working_directory=working_directory,
    )

    if not checks:
        checks.append(
            _build_check(
                "manual_review",
                True,
                [format_display_path(path) for path in modified_paths],
                "No automatic validator matched the modified file types. Do a targeted manual review before finalizing.",
            )
        )

    passed_checks, failed_checks, skipped_checks = _split_checks_by_status(checks)
    primary_failure = _select_primary_failure(failed_checks)
    overall_ok = all(bool(check["ok"]) for check in checks)
    return build_tool_success(
        "validate_changes",
        response_schema=ValidateChangesResponseSchema,
        ok=overall_ok,
        modified_files=[format_display_path(path) for path in modified_paths],
        checks=checks,
        passed_checks=passed_checks,
        failed_checks=failed_checks,
        skipped_checks=skipped_checks,
        primary_failure=primary_failure,
        suggested_next_actions=_build_next_actions(
            primary_failure,
            skipped_checks,
        ),
        summary=(
            "Automatic validation passed."
            if overall_ok
            else "Automatic validation found issues. Fix them and validate again."
        ),
        retryable=True if not overall_ok else None,
        suggested_action=(
            "fix_primary_failure_then_rerun_validation" if not overall_ok else None
        ),
    )
