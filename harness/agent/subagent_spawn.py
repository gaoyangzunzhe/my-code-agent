from __future__ import annotations

from harness.schema.subagent_schema import SubagentResultSchema, SubagentTaskSchema
from harness.agent.subagent import run_subagent_task
from harness.agent.subagent_scheduler import run_subagent_tasks


def spawn_subagent(description: str) -> str:
    task = SubagentTaskSchema(
        task_id="subagent-single",
        name="single_subagent_task",
        description=description,
        expected_output="返回简洁摘要和关键证据。",
        read_only=False,
    )
    result = run_subagent_task(task)
    return result.summary if result.success else (result.error or "")


def spawn_subagents(
    tasks: list[SubagentTaskSchema],
    *,
    max_workers: int = 3,
) -> list[SubagentResultSchema]:
    return run_subagent_tasks(tasks, max_workers=max_workers)


class SubagentExecutorService:
    """实现 harness.tools.subagent.SubagentExecutorPort 的默认执行器。"""

    def spawn(self, description: str) -> str:
        return spawn_subagent(description)

    def spawn_many(
        self,
        tasks: list[SubagentTaskSchema],
        max_workers: int = 3,
    ) -> list[SubagentResultSchema]:
        return spawn_subagents(tasks, max_workers=max_workers)
