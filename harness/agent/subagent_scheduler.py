from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor, as_completed

from harness.protocol.events import emit_event
from harness.schema.subagent_schema import SubagentResultSchema, SubagentTaskSchema
from harness.agent.subagent import run_subagent_task
from harness.runtime.context import (
    RuntimeContext,
    clone_runtime_context,
    set_runtime_context,
)


def _build_actor_name(index: int) -> str:
    return f"subagent#{index}"


def _run_subagent_task_with_context(
    task: SubagentTaskSchema,
    runtime_context: RuntimeContext,
    *,
    actor_name: str,
) -> SubagentResultSchema:
    worker_context = clone_runtime_context(runtime_context)
    worker_context.actor_kind = "subagent"
    worker_context.actor_name = actor_name
    set_runtime_context(worker_context)
    return run_subagent_task(task)


def run_subagent_tasks(
    tasks: list[SubagentTaskSchema],
    *,
    max_workers: int = 3,
) -> list[SubagentResultSchema]:
    if not tasks:
        return []

    worker_count = max(1, min(max_workers, len(tasks)))
    emit_event(
        "subagent_started",
        payload={
            "count": len(tasks),
            "max_workers": worker_count,
            "message": f"正在并发执行 {len(tasks)} 个 subagent 任务，最大并发数 {worker_count}",
        },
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
                actor_name=_build_actor_name(index),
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

            emit_event(
                "subagent_finished",
                payload={
                    "task_id": task.task_id,
                    "name": task.name,
                    "success": result.success,
                    "index": index,
                },
            )
            ordered_results[task.task_id] = result

    return [ordered_results[task.task_id] for task in tasks]
