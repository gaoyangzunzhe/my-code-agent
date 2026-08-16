from __future__ import annotations

import re

from utils.messages import HumanMessage, SystemMessage

from hooks import run_before_llm_hooks
from schema.subagent_schema import SubagentResultSchema, SubagentTaskSchema
from tools.agent_team_tools import (
    collect_agent_team_inbox_tool,
    send_agent_team_message_tool,
)
from tools.command_tools import run_command_tool
from tools.file_tools import (
    apply_file_edits_tool,
    edit_file_tool,
    read_file_tool,
    search_paths_tool,
    search_text_tool,
    write_file_tool,
)
from tools.skill_tools import load_skill_tool
from tools.validation_tools import validate_changes_tool
from utils.agent_init import initialize_agent_runtime
from utils.agent_runtime import execute_tool_call_with_prefix
from utils.cecurity import get_working_directory, get_workspace_root
from utils.llm import load_llm
from utils.message_utils import extract_text_content
from utils.project_rules import build_project_rules_section
from utils.runtime_context import get_runtime_context


SUBAGENT_MAX_STEPS = 10
SECTION_HEADERS = {
    "summary": "SUMMARY:",
    "findings": "FINDINGS:",
    "suggestions": "SUGGESTIONS:",
    "related_files": "RELATED_FILES:",
}


def _normalize_task_mode(task: SubagentTaskSchema) -> str:
    if task.mode in {"review", "implement"}:
        return task.mode
    if task.read_only:
        return "read_only"
    return "implement"


def _build_subagent_system_prompt(task: SubagentTaskSchema) -> str:
    workspace_root = get_workspace_root()
    working_directory = get_working_directory()
    task_mode = _normalize_task_mode(task)
    is_teammate = task.agent_role == "teammate"

    if task_mode == "implement":
        permission_line = "You may perform scoped code changes inside the allowed workspace."
        tool_line = "You may use file tools, command tools, validate_changes_tool, and load_skill_tool."
        mode_guidance = (
            "Focus on minimal, targeted implementation changes. If an edit_conflict happens, reread the latest file and retry once on the latest content hash."
        )
        output_rule = "Return a concise summary of what changed, why it changed, and whether more validation is needed."
    elif task_mode == "review":
        permission_line = "You are read-only. Do not modify files or switch working directory."
        tool_line = "You may use read_file_tool, search_paths_tool, search_text_tool, run_command_tool, and load_skill_tool."
        mode_guidance = "Focus on bugs, regressions, path issues, validation gaps, and high-risk implementation mistakes."
        output_rule = "Use the exact sections SUMMARY, FINDINGS, SUGGESTIONS, and RELATED_FILES in your final answer."
    else:
        permission_line = "You are read-only. Do not modify files or switch working directory."
        tool_line = "You may use read_file_tool, search_paths_tool, search_text_tool, run_command_tool, and load_skill_tool."
        mode_guidance = "Focus on collecting facts and returning a concise, useful summary."
        output_rule = "Do not write a long process log. Return only the useful result for the parent agent."

    identity_line = (
        "You are a long-lived teammate agent."
        if is_teammate
        else "You are a short-lived subagent."
    )
    lifecycle_line = (
        "You may rely on your recent task summaries and teammate messages as persistent local context."
        if is_teammate
        else "Your context is temporary and will be discarded after this task."
    )
    communication_line = ""
    if task.enable_agent_team_tools:
        communication_line = (
            "If you need to coordinate, use send_agent_team_message_tool to message a teammate or the main agent, and use collect_agent_team_inbox_tool to check your inbox."
        )

    return "\n".join(
        [
            identity_line,
            lifecycle_line,
            "Prefer tools over guessing.",
            "For file changes, prefer read_file_tool -> content_hash -> apply_file_edits_tool/edit_file_tool(expected_hash=...).",
            permission_line,
            tool_line,
            mode_guidance,
            output_rule,
            communication_line,
            f"Current sub-task name: {task.name}",
            f"Current sub-task goal: {task.description}",
            f"Expected output: {task.expected_output}",
            f"Workspace root: {workspace_root}",
            f"Working directory: {working_directory}",
            build_project_rules_section(),
            "Only return content that is useful to the parent agent.",
        ]
    )


def get_subagent_tools(
    read_only: bool = False,
    enable_agent_team_tools: bool = False,
) -> list:
    if read_only:
        tools = [
            run_command_tool,
            read_file_tool,
            search_paths_tool,
            search_text_tool,
            load_skill_tool,
        ]
    else:
        tools = [
            run_command_tool,
            read_file_tool,
            edit_file_tool,
            apply_file_edits_tool,
            write_file_tool,
            search_paths_tool,
            search_text_tool,
            load_skill_tool,
            validate_changes_tool,
        ]

    if enable_agent_team_tools:
        tools.extend(
            [
                send_agent_team_message_tool,
                collect_agent_team_inbox_tool,
            ]
        )
    return tools


def _extract_section_block(text: str, section_name: str) -> str:
    header = SECTION_HEADERS[section_name]
    all_headers = [re.escape(value) for value in SECTION_HEADERS.values()]
    next_headers_pattern = "|".join(all_headers)
    pattern = rf"{re.escape(header)}\s*(.*?)(?=(?:{next_headers_pattern})|\Z)"
    match = re.search(pattern, text, flags=re.DOTALL)
    if not match:
        return ""
    return match.group(1).strip()


def _parse_list_block(block: str) -> list[str]:
    if not block:
        return []

    values: list[str] = []
    for raw_line in block.splitlines():
        line = raw_line.strip()
        if not line:
            continue
        if line.startswith(("- ", "* ")):
            line = line[2:].strip()
        elif re.match(r"^\d+\.\s+", line):
            line = re.sub(r"^\d+\.\s+", "", line).strip()

        if not line or line.lower() in {"n/a", "none"}:
            continue
        values.append(line)

    return values


def _build_review_result(task: SubagentTaskSchema, text: str) -> SubagentResultSchema:
    summary_block = _extract_section_block(text, "summary")
    findings_block = _extract_section_block(text, "findings")
    suggestions_block = _extract_section_block(text, "suggestions")
    related_files_block = _extract_section_block(text, "related_files")

    summary = summary_block.strip() if summary_block else text.strip()
    findings = _parse_list_block(findings_block)
    suggestions = _parse_list_block(suggestions_block)
    related_files = _parse_list_block(related_files_block)

    return SubagentResultSchema(
        task_id=task.task_id,
        name=task.name,
        success=True,
        summary=summary,
        findings=findings,
        suggestions=suggestions,
        related_files=related_files,
    )


def _build_default_result(task: SubagentTaskSchema, text: str) -> SubagentResultSchema:
    return SubagentResultSchema(
        task_id=task.task_id,
        name=task.name,
        success=True,
        summary=text,
    )


def run_subagent_task(
    task: SubagentTaskSchema,
    *,
    log_prefix: str = "subagent> ",
) -> SubagentResultSchema:
    payload = {
        "messages": [
            {"role": "user", "content": task.description},
        ]
    }
    initialize_agent_runtime(payload)
    runtime_context = get_runtime_context()
    runtime_context.actor_kind = task.agent_role
    runtime_context.actor_name = task.actor_name

    is_allowed, blocked_message = run_before_llm_hooks(payload)
    if not is_allowed:
        return SubagentResultSchema(
            task_id=task.task_id,
            name=task.name,
            success=False,
            summary="",
            error=blocked_message or "subagent blocked before llm",
        )

    task_mode = _normalize_task_mode(task)
    tools = get_subagent_tools(
        read_only=task_mode != "implement",
        enable_agent_team_tools=task.enable_agent_team_tools,
    )
    tool_map = {tool.name: tool for tool in tools}
    bound_llm = load_llm().bind_tools(tools)
    messages = [
        SystemMessage(content=_build_subagent_system_prompt(task)),
        HumanMessage(content=task.description),
    ]

    for _step in range(1, SUBAGENT_MAX_STEPS + 1):
        response = bound_llm.invoke(messages)
        messages.append(response)

        if not response.tool_calls:
            final_text = extract_text_content(response.content)
            if task_mode == "review":
                return _build_review_result(task, final_text)
            return _build_default_result(task, final_text)

        for tool_call in response.tool_calls:
            messages.append(
                execute_tool_call_with_prefix(tool_call, tool_map, log_prefix=log_prefix)
            )

    return SubagentResultSchema(
        task_id=task.task_id,
        name=task.name,
        success=False,
        summary="",
        error="subagent reached max steps without final answer",
    )
