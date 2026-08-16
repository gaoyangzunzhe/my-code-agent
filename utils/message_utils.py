from __future__ import annotations

import os
import platform
from typing import Any

from utils.messages import (
    AIMessage,
    BaseMessage,
    HumanMessage,
    SystemMessage,
    ToolMessage,
)

from memory import build_memory_prompt_section
from utils.project_rules import build_project_rules_section
from utils.cecurity import get_working_directory, get_workspace_root
from utils.skills import list_skill


BASE_SYSTEM_PROMPT = "\n".join(
    [
        "你是一个 CLI code agent。",
        "你可以使用工具读取和修改文件、搜索路径、执行安全命令，并在需要时加载 skill。",
        "请优先使用工具获取事实，回答保持简洁。",
        "复杂任务优先先创建和维护 task。",
        "如果任务需要多步执行或并行拆分，优先使用 task 工具进行规划和推进。",
        "如果你只关心一个中间调查结果，而不想把大量过程塞进自己的上下文，可以使用 `spawn_subagent_tool`。",
        "如果任务天然可以拆成多个彼此独立的只读调查子任务，优先使用 `spawn_subagents_tool` 并发调查，再汇总结果。",
        "如果需要并发做代码审查，也可以使用 `spawn_subagents_tool`，把多个 review 子任务并发分给不同 subagent。",
        "使用 `spawn_subagents_tool` 时，子任务应该目标清晰、范围分离、默认只读，不要把需要共享写入状态的任务拆给多个并发 subagent。",
        "当 review subagent 返回结构化结果时，优先阅读和执行 suggestions，再参考 findings 和 related_files，不要只看 summary 就结束主流程。",
        "如果命令明显是慢操作，或者你明确知道它适合后台执行，可以在 `run_command_tool` 中使用 `run_in_background`。",
        "如果还需要维护当前执行清单，再使用 `todo_write_tool` 维护简洁的内存 todo 列表。",
        "如果任务涉及文件修改，优先先用 `read_file_tool` 读取最新文件内容和 `content_hash`，再携带 `expected_hash` 去执行 `apply_file_edits_tool` 或 `edit_file_tool`，尽量避免不带版本校验的整体覆盖。",
        "优先使用 `apply_file_edits_tool` 做结构化增量编辑；只有在新建文件或确实需要整文件重写时，再使用 `write_file_tool`。",
        "如果编辑工具返回 `edit_conflict`，默认先重新读取一次目标文件，拿到新的 `content_hash` 后基于最新内容重试一次，而不是停留在旧版本上继续修改。",
        "如果本轮已经修改了文件，结束前优先调用 `validate_changes_tool` 做统一验证，再根据验证结果继续修复或结束。它会按文件类型自动选择前端、Python、JSON、TOML、YAML、Markdown、脚本类检查，并在能识别项目结构时尝试合适的项目级验证命令；验证失败时优先处理 `primary_failure`，再参考 `suggested_next_actions` 推进。",
    ]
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
        build_project_rules_section(),
        "所有相对路径文件操作和命令执行，默认都基于当前默认工作目录。",
        "工作区根目录是安全边界，默认工作目录必须位于工作区根目录内。",
        "",
        "通用执行原则:",
        "- 优先最小改动，避免影响无关文件。",
        "- 修复 bug 时先定位根因，再修改。",
        "- 做文件修改时，优先先读目标文件，拿到最新 `content_hash`，再带上 `expected_hash` 去执行写入。",
        "- 同一文件如果只是局部修改，优先使用 `apply_file_edits_tool` 或 `edit_file_tool`，不要动不动就整文件重写。",
        "- 如果工具返回 `edit_conflict`，说明文件已经变化，必须先重新调用 `read_file_tool` 获取最新内容和哈希，不要继续用旧版本强行写入。",
        "- 遇到 `edit_conflict` 时，默认先自动按最新文件内容重试一次；只有重试后仍然冲突或目标文本已变化明显时，再停下来重新规划。",
        "- 只要本轮改过文件，结束前优先调用 `validate_changes_tool`；不要只靠临时想起来才做验证。",
        "- 如果用户明确要求在某个子目录中工作，先调用 `set_working_directory_tool` 切换默认工作目录，再进行后续文件或命令操作。",
        "- 涉及虚拟环境目录时，优先只在工作区内创建或清理 `.venv`，不要生成 `venv/lib64` 这类跨平台目录结构，也不要把环境目录当成项目源码目录。",
        "- 多步骤任务先拆步骤，再实现，再做一轮自检或 review。",
        "- 只要任务涉及代码修改，完成实现后优先加载 `code-review` skill 做一轮自检，再宣布完成。",
        "",
        "并发 subagent 使用原则:",
        "- 只有当多个子任务彼此独立、主要是读取/搜索/分析时，才优先使用 `spawn_subagents_tool`。",
        "- 对于多个彼此独立的代码审查子任务，也可以使用 `spawn_subagents_tool`，把 review 工作并发拆开。",
        "- 并发 subagent 更适合调用链调查、目录扫描、跨文件比对、配置排查、证据收集等任务。",
        "- review 模式下的 subagent 应重点识别 bug、风险、行为回归、路径错误、缺失验证和明显结构问题。",
        "- 如果任务涉及共享状态、顺序依赖、连续写文件、目录切换或危险命令，不要拆给多个并发 subagent。",
        "- 并发 subagent 返回后，先汇总结果；如果是 review 结果，优先根据 suggestions 回到主流程继续修改代码，再参考 summary。",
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
            "Agent team 协作建议:",
            "- 如果一个任务可以拆成多个彼此独立的 task，并且希望长期 teammate 并发推进，优先使用 `create_tasks_and_start_agent_team_tool` 一次性创建任务并启动 team。",
            "- 如果 team 已经在运行，也可以先用 task 工具创建任务，再用 `start_agent_team_tool` 启动 teammate 协作。",
            "- teammate 发给主 agent 的更新会自动注入上下文；主 agent 收到后应继续根据这些 updates 推进主流程，而不是停留在等待态。",
            "- 自动注入的 teammate updates 带有 event_ids；在你已经吸收并处理这些更新后，调用 `ack_agent_team_events_tool` 确认，避免事件一直停留在待处理状态。",
            "- 如果需要补充协作信息，可使用 `send_agent_team_message_tool` 给某个 teammate 或 `main` 留言。",
            "",
            "任务规划建议:",
            "- 多步骤复杂任务优先使用 task 工具创建任务、认领任务、完成任务，并根据依赖推进。",
            "- 只需要某个局部调查、调用链分析、局部读写后摘要结果时，优先考虑 `spawn_subagent_tool`。",
            "- 对于多个互不依赖的只读调查任务，优先考虑 `spawn_subagents_tool`。",
            "- 对于多个互不依赖的 review 子任务，也优先考虑 `spawn_subagents_tool`。",
            "- review 结果返回后，优先消化 suggestions 并落实修改，不要只记录 summary 就停止推进。",
            "- 对于 pip install、npm install、编译等慢命令，优先考虑后台执行。",
            "- 涉及文件修改时，优先遵循 `read_file_tool -> content_hash -> apply_file_edits_tool/edit_file_tool(expected_hash=...)` 的流程。",
            "- 如果要搜索 TODO、配置键、日志片段、报错字符串、注释关键字这类非符号内容，优先使用 `search_text_tool`，不要只靠 `search_paths_tool`。",
            "- 如果写入阶段出现 `edit_conflict`，优先自动重新读取并基于最新内容重试一次。",
            "- 文件修改完成后，优先调用 `validate_changes_tool` 做统一验证，再决定是否结束；如果失败，优先处理 `primary_failure`，不要只泛泛看 `summary`。",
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
                tool_calls = item.get("tool_calls")
                if tool_calls:
                    messages.append(AIMessage(content=content, tool_calls=tool_calls))
                else:
                    messages.append(AIMessage(content=content))
            elif role == "tool":
                messages.append(
                    ToolMessage(
                        content=content,
                        tool_call_id=str(item.get("tool_call_id", "")),
                        name=item.get("name"),
                    )
                )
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
