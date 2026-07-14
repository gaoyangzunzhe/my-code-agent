from __future__ import annotations

import re

from langchain_core.messages import HumanMessage, SystemMessage

from hooks import run_before_llm_hooks
from schema.subagent_schema import SubagentResultSchema, SubagentTaskSchema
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

    if task_mode == "implement":
        permission_line = "你可以在允许范围内执行局部修改任务。"
        tool_line = "你可使用的工具包括文件工具、命令行工具和 load_skill_tool。"
        mode_guidance = "你的任务是局部实现或局部修改，优先最小改动，并在结束前复查是否真的满足目标。遇到 edit_conflict 时，先重新读取目标文件并基于最新 content_hash 自动重试一次。完成修改后，优先调用 validate_changes_tool 做统一验证。"
        output_rule = "输出要简洁说明改了什么、为什么这样改、是否还需要进一步验证。"
    elif task_mode == "review":
        permission_line = "你当前是只读子 agent，不允许修改文件，不允许切换工作目录。"
        tool_line = "你可使用的工具只有：read_file_tool、search_paths_tool、search_text_tool、load_skill_tool、run_command_tool。"
        mode_guidance = "你的任务是审查代码。优先识别 bug、风险、行为回归、路径错误、缺失验证和明显结构问题。"
        output_rule = "\n".join(
            [
                "你的最终回复必须使用下面的固定结构：",
                "SUMMARY:",
                "- 一到三行总结",
                "FINDINGS:",
                "- 每行一个发现；如果没有明显问题，写 - 未发现明显问题",
                "SUGGESTIONS:",
                "- 每行一个建议；如果没有建议，写 - 无",
                "RELATED_FILES:",
                "- 每行一个相关文件路径；如果没有，写 - 无",
            ]
        )
    else:
        permission_line = "你当前是只读子 agent，不允许修改文件，不允许切换工作目录。"
        tool_line = "你可使用的工具只有：read_file_tool、search_paths_tool、search_text_tool、load_skill_tool、run_command_tool。"
        mode_guidance = "你的任务是局部调查或证据收集，优先返回简洁事实摘要。"
        output_rule = "输出尽量紧凑，不要写成长篇过程。"

    return "\n".join(
        [
            "你是一个短生命周期的子 agent。",
            "你的上下文是独立且临时的，任务结束后上下文会被丢弃。",
            "你只服务于主 agent，优先用工具获取事实。",
            "涉及文件修改时，优先遵循 read_file_tool -> content_hash -> apply_file_edits_tool/edit_file_tool(expected_hash=...) 的流程。",
            permission_line,
            tool_line,
            mode_guidance,
            output_rule,
            f"当前子任务名称: {task.name}",
            f"当前子任务目标: {task.description}",
            f"期望输出: {task.expected_output}",
            f"当前工作区根目录: {workspace_root}",
            f"当前默认工作目录: {working_directory}",
            build_project_rules_section(),
            "如果最终需要回复，只返回对主 agent 有用的内容，不要输出冗长过程。",
        ]
    )


def get_subagent_tools(read_only: bool = False) -> list:
    if read_only:
        return [
            run_command_tool,
            read_file_tool,
            search_paths_tool,
            search_text_tool,
            load_skill_tool,
        ]

    return [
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

        if not line or line == "无":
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
    tools = get_subagent_tools(read_only=task_mode != "implement")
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
