from __future__ import annotations

from langchain_core.messages import HumanMessage, SystemMessage

from hooks import run_before_llm_hooks
from tools.command_tools import run_command_tool
from tools.file_tools import edit_file_tool, read_file_tool, search_paths_tool, write_file_tool
from tools.skill_tools import load_skill_tool
from utils.agent_init import initialize_agent_runtime
from utils.agent_runtime import execute_tool_call_with_prefix
from utils.cecurity import get_working_directory, get_workspace_root
from utils.llm import load_llm
from utils.message_utils import extract_text_content


SUBAGENT_MAX_STEPS = 10


def _build_subagent_system_prompt() -> str:
    workspace_root = get_workspace_root()
    working_directory = get_working_directory()
    return "\n".join(
        [
            "你是一个聚焦型子 agent。",
            "你的上下文是独立且临时的，任务结束后上下文会被丢弃。",
            "你只服务于主 agent，只需要完成当前调查、读取、修改或执行任务。",
            "优先使用工具获取事实。",
            "如果最终需要回复，只返回对主 agent 有用的简洁摘要，不要输出冗长过程。",
            "你可以使用的工具只有：文件相关工具、命令行工具、load_skill_tool。",
            f"当前工作区根目录: {workspace_root}",
            f"当前默认工作目录: {working_directory}",
        ]
    )


def _get_subagent_tools() -> list:
    return [
        run_command_tool,
        read_file_tool,
        edit_file_tool,
        write_file_tool,
        search_paths_tool,
        load_skill_tool,
    ]


def spawn_subagent(description: str) -> str:
    payload = {
        "messages": [
            {"role": "user", "content": description},
        ]
    }
    initialize_agent_runtime(payload)

    is_allowed, blocked_message = run_before_llm_hooks(payload)
    if not is_allowed:
        return blocked_message or "subagent blocked before llm"

    tools = _get_subagent_tools()
    tool_map = {tool.name: tool for tool in tools}
    bound_llm = load_llm().bind_tools(tools)
    messages = [
        SystemMessage(content=_build_subagent_system_prompt()),
        HumanMessage(content=description),
    ]

    for _step in range(1, SUBAGENT_MAX_STEPS + 1):
        response = bound_llm.invoke(messages)
        messages.append(response)

        if not response.tool_calls:
            return extract_text_content(response.content)

        for tool_call in response.tool_calls:
            messages.append(
                execute_tool_call_with_prefix(tool_call, tool_map, "subagent> ")
            )

    return "subagent reached max steps without final answer"
