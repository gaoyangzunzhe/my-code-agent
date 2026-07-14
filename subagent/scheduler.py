from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor, as_completed

from schema.subagent_schema import SubagentResultSchema, SubagentTaskSchema
from subagent.entity import run_subagent_task
from utils.cli_style import print_color_prefix
from utils.runtime_context import (
    RuntimeContext,
    clone_runtime_context,
    set_runtime_context,
)


def _build_subagent_log_prefix(index: int) -> str:
    return f"subagent#{index}> "


def _run_subagent_task_with_context(
    task: SubagentTaskSchema,
    runtime_context: RuntimeContext,
    *,
    log_prefix: str,
) -> SubagentResultSchema:
    set_runtime_context(clone_runtime_context(runtime_context))
    return run_subagent_task(task, log_prefix=log_prefix)


def run_subagent_tasks(
    tasks: list[SubagentTaskSchema],
    *,
    max_workers: int = 3,
) -> list[SubagentResultSchema]:
    if not tasks:
        return []

    worker_count = max(1, min(max_workers, len(tasks)))
    print_color_prefix(
        "agent> ",
        "cyan",
        f"正在并发执行 {len(tasks)} 个 subagent 任务，最大并发数 {worker_count}",
    )

    indexed_tasks = list(enumerate(tasks, start=1))
    ordered_results: dict[str, SubagentResultSchema] = {}
    parent_runtime_context = clone_runtime_context()

    with ThreadPoolExecutor(max_workers=worker_count) as executor:
        future_map = {
            executor.submit(
                _run_subagent_task_with_context,
                task,
                parent_runtime_context,
                log_prefix=_build_subagent_log_prefix(index),
            ): (index, task)
            for index, task in indexed_tasks
        }

        for future in as_completed(future_map):
            index, task = future_map[future]
            try:
                result = future.result()
            except Exception as exc:  # pragma: no cover
                result = SubagentResultSchema(
                    task_id=task.task_id,
                    name=task.name,
                    success=False,
                    summary="",
                    error=str(exc),
                )

            status_text = "完成" if result.success else "失败"
            print_color_prefix(
                "agent> ",
                "cyan",
                f"subagent#{index} {status_text}: {task.name}",
            )
            ordered_results[task.task_id] = result

    return [ordered_results[task.task_id] for task in tasks]
