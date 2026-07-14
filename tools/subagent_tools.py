from __future__ import annotations

import json

from langchain_core.tools import tool

from protocol.tool_protocol import build_tool_success
from schema.subagent_schema import (
    SpawnSubagentInputSchema,
    SpawnSubagentsInputSchema,
    SubagentTaskSchema,
)
from subagent.spawn_subagent import spawn_subagent, spawn_subagents


@tool(args_schema=SpawnSubagentInputSchema)
def spawn_subagent_tool(description: str) -> str:
    """创建一个独立上下文的短生命周期子 agent，完成局部调查或局部修改，并只返回最终摘要。"""
    summary = spawn_subagent(description)
    return build_tool_success("spawn_subagent", summary=summary)


@tool(args_schema=SpawnSubagentsInputSchema)
def spawn_subagents_tool(tasks: list[dict], max_workers: int = 3) -> str:
    """并发创建多个子 agent，用于并行调查或代码审查子任务；默认优先用于只读和 review 模式。

    review 任务示例：
    tasks = [
        {
            "task_id": "frontend-review",
            "name": "审查前端页面",
            "description": "审查 web/index.html、web/style.css、web/game.js，找出明显 bug、结构问题、资源引用问题和缺失验证点。",
            "mode": "review",
            "expected_output": "返回 summary、findings、suggestions、related_files",
            "read_only": True
        },
        {
            "task_id": "backend-review",
            "name": "审查后端接口",
            "description": "审查 backend/app.py 和相关模块，找出接口契约风险、路径错误、未处理异常和明显回归风险。",
            "mode": "review",
            "expected_output": "返回 summary、findings、suggestions、related_files",
            "read_only": True
        }
    ]

    使用建议：
    - review 模式下，优先让每个子任务聚焦一个明确范围
    - 主 agent 收到结果后，不要只看 summary，要优先参考 suggestions 回到主流程继续修改代码
    """
    task_models = [task if isinstance(task, SubagentTaskSchema) else SubagentTaskSchema.model_validate(task) for task in tasks]
    results = spawn_subagents(task_models, max_workers=max_workers)
    merged_suggestions = [
        {
            "task_id": result.task_id,
            "name": result.name,
            "suggestion": suggestion,
        }
        for result in results
        for suggestion in result.suggestions
    ]
    merged_related_files = sorted(
        {
            related_file
            for result in results
            for related_file in result.related_files
        }
    )
    return build_tool_success(
        "spawn_subagents",
        results=[result.model_dump() for result in results],
        combined_summaries=[
            {
                "task_id": result.task_id,
                "name": result.name,
                "summary": result.summary,
                "findings": result.findings,
                "suggestions": result.suggestions,
                "related_files": result.related_files,
            }
            for result in results
        ],
        merged_suggestions=merged_suggestions,
        merged_related_files=merged_related_files,
        success_count=sum(1 for result in results if result.success),
        failed_count=sum(1 for result in results if not result.success),
    )
