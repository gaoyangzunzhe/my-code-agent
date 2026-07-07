from __future__ import annotations

import os
import platform
from typing import Any

from langchain_core.messages import (
    AIMessage,
    BaseMessage,
    HumanMessage,
    SystemMessage,
    ToolMessage,
)

from memory import build_memory_prompt_section
from utils.cecurity import get_working_directory, get_workspace_root
from utils.skills import list_skill


BASE_SYSTEM_PROMPT = (
    "你是一个 CLI code agent。"
    "你可以使用工具读取和修改文件、搜索路径、执行安全命令，并在需要时加载 skill。"
    "请优先使用工具获取事实，回答保持简洁。"
    "复杂任务优先先创建和维护 task。"
    "如果任务需要多步执行或并行拆分，优先使用 task 工具进行规划和推进。"
    "如果你只关心一个中间调查结果，而不想把大量过程塞进自己的上下文，可以使用 spawn_subagent_tool。"
    "如果命令明显是慢操作，或者你明确知道它适合后台执行，可以在 run_command_tool 中使用 run_in_background。"
    "如果还需要维护当前执行清单，再使用 todo_write_tool 维护简洁的内存 todo 列表。"
)


def _build_runtime_environment_section() -> list[str]:
    platform_name = platform.system() or os.name
    shell_hint = "PowerShell/cmd" if os.name == "nt" else "bash/zsh"
    python_entry = ".venv\\Scripts\\python.exe" if os.name == "nt" else ".venv/bin/python"

    return [
        "运行环境:",
        f"- 当前平台: {platform_name}",
        f"- 当前 shell 风格: {shell_hint}",
        f"- 当前 Python 入口偏好: {python_entry}",
        "- 不要写死操作系统；命令、路径分隔符、虚拟环境结构都要跟着当前平台判断。",
    ]


def build_system() -> str:
    workspace_root = get_workspace_root()
    working_directory = get_working_directory()
    skills = list_skill()

    prompt_lines = [
        BASE_SYSTEM_PROMPT,
        "",
        f"当前工作区根目录: {workspace_root}",
        f"当前默认工作目录: {working_directory}",
        *_build_runtime_environment_section(),
        "所有相对路径文件操作和命令执行，默认都基于当前默认工作目录。",
        "工作区根目录是安全边界，默认工作目录必须位于工作区根目录内。",
        "",
        "通用执行原则:",
        "- 优先最小改动，避免影响无关文件。",
        "- 修复 bug 时先定位根因，再修改。",
        "- 如果用户明确要求在某个子目录下工作，先调用 `set_working_directory_tool` 切换默认工作目录，再进行后续文件或命令操作。",
        "- 涉及虚拟环境目录时，优先只在工作区内创建或清理 `.venv`，不要生成 `venv/lib64` 这类跨平台目录结构，也不要把环境目录当成项目源码目录。",
        "- 多步骤任务先拆步骤，再实现，再做一轮自检或 review。",
        "- 只要任务涉及代码修改，完成实现后优先加载 `code-review` skill 做一轮自检，再宣布完成。",
        "",
        "前端质量约束:",
        "- 不要生成模板味很重、组件库默认风格、随手拼凑的页面。",
        "- 页面必须有明确的视觉方向，包括配色、层次、间距、排版和交互反馈，而不是只有“能显示”。",
        "- 避免单纯白底黑字、默认字体栈、默认按钮样式、无重点的通栏堆砌布局。",
        "- 如果是在现有站点里继续开发，优先延续已有视觉语言；如果是新页面，要主动建立一个清晰且一致的设计方向。",
        "- 前端任务完成前，不要只因为文件写出来了就宣布完成；至少做一轮结构检查和明显错误检查。",
        "- 处理 HTML/CSS/JS 页面时，优先在完成后调用 `review_frontend_tool`，根据结果修正问题，再给出最终答复。",
        "",
        "前端任务流程约束:",
        "- 如果用户指定了目标目录，例如 `web`、`site`、`demo`，先切换到该目录。",
        "- 先用简短步骤规划页面结构和实现顺序，再开始写文件。",
        "- 写完后先 review 一轮：检查目录是否正确、入口文件是否正确、资源引用是否存在、HTML/CSS/JS 是否有明显错误。",
        "- 如果当前任务明显属于网页、落地页、交互页面、小游戏、可视化页面、前端重构等场景，优先加载合适的前端 skill。",
        "",
        "可用 skills:",
    ]

    if skills:
        for skill in skills:
            prompt_lines.append(f"- {skill['name']}: {skill['description']}")
        prompt_lines.append("")
        prompt_lines.append(
            "当用户任务明显匹配某个 skill 时，先使用 `load_skill_tool` 加载对应 skill，再继续执行。"
        )
    else:
        prompt_lines.append("- 当前没有可用 skill。")

    prompt_lines.extend(
        [
            "",
            build_memory_prompt_section(),
            "",
            "任务规划建议:",
            "- 多步骤复杂任务优先使用 task 工具创建任务、认领任务、完成任务，并根据依赖推进。",
            "- 只需要某个局部调查、调用链分析、局部读写后摘要结果时，优先考虑 `spawn_subagent_tool`。",
            "- 对于 pip install、npm install、编译等慢命令，优先考虑后台执行。",
            "- 需要给自己维护一个当前短清单时，再使用 `todo_write_tool` 更新 todo 列表。",
        ]
    )

    return "\n".join(prompt_lines)


def normalize_messages(payload: dict[str, Any]) -> list[BaseMessage]:
    if "messages" in payload:
        messages: list[BaseMessage] = []
        for item in payload["messages"]:
            role = item.get("role")
            content = item.get("content", "")
            if role == "system":
                messages.append(SystemMessage(content=content))
            elif role == "assistant":
                messages.append(AIMessage(content=content))
            else:
                messages.append(HumanMessage(content=content))
        return messages

    prompt = payload.get("prompt") or payload.get("input")
    if not prompt:
        raise ValueError("payload must contain 'messages' or 'prompt'.")

    return [
        SystemMessage(content=payload.get("system_prompt", build_system())),
        HumanMessage(content=prompt),
    ]


def ensure_system_message(messages: list[BaseMessage]) -> list[BaseMessage]:
    if messages and isinstance(messages[0], SystemMessage):
        return messages
    return [SystemMessage(content=build_system()), *messages]


def extract_text_content(content: Any) -> str:
    if isinstance(content, str):
        return content

    if isinstance(content, list):
        text_parts: list[str] = []
        for item in content:
            if isinstance(item, dict) and item.get("type") == "text":
                text_parts.append(item.get("text", ""))
        return "\n".join(part for part in text_parts if part).strip()

    return str(content)


def serialize_message(message: BaseMessage) -> dict[str, Any]:
    role = "assistant"
    if isinstance(message, SystemMessage):
        role = "system"
    elif isinstance(message, HumanMessage):
        role = "user"
    elif isinstance(message, ToolMessage):
        role = "tool"

    data: dict[str, Any] = {
        "role": role,
        "content": extract_text_content(message.content),
    }

    tool_calls = getattr(message, "tool_calls", None)
    if tool_calls:
        data["tool_calls"] = tool_calls

    if isinstance(message, ToolMessage):
        data["name"] = message.name
        data["tool_call_id"] = message.tool_call_id

    return data
