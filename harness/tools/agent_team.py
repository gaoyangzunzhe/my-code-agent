from __future__ import annotations

from typing import Any, Protocol

from harness.tools.base import Tool, tool
from harness.protocol.tools import build_tool_error, build_tool_success
from harness.schema.agent_team_extra_schema import (
    AckAgentTeamEventsInputSchema,
    CollectAgentTeamInboxInputSchema,
    CreateTasksAndStartAgentTeamInputSchema,
    SendAgentTeamMessageInputSchema,
)
from harness.schema.agent_team_schema import (
    AgentTeammateConfigSchema,
    CollectAgentTeamEventsInputSchema,
    StartAgentTeamInputSchema,
)


class AgentTeamServicePort(Protocol):
    """工具层依赖的团队服务端口；由 agent 组装层注入实现。"""

    def start(self, teammate_configs: list[AgentTeammateConfigSchema]) -> dict[str, Any]: ...
    def create_tasks_and_start(self, task_drafts: list, teammate_configs: list) -> dict[str, Any]: ...
    def stop(self) -> dict[str, Any]: ...
    def list(self) -> dict[str, Any]: ...
    def send_message(self, recipient: str, message: str, related_task_id: int | None = None) -> dict[str, Any]: ...
    def collect_events(self, limit: int = 20, clear: bool = True) -> dict[str, Any]: ...
    def ack_main_updates(self, event_ids: list[int]) -> dict[str, Any]: ...
    def collect_inbox(self, limit: int = 20, clear: bool = True) -> dict[str, Any]: ...


def _validate_teammates(teammates: list) -> list[AgentTeammateConfigSchema]:
    return [
        item
        if isinstance(item, AgentTeammateConfigSchema)
        else AgentTeammateConfigSchema.model_validate(item)
        for item in teammates
    ]


def create_agent_team_tools(service: AgentTeamServicePort) -> list[Tool]:
    """创建主 agent 使用的全部 agent team 工具；依赖注入团队服务。"""

    @tool(args_schema=StartAgentTeamInputSchema)
    def start_agent_team_tool(teammates: list[AgentTeammateConfigSchema | dict]) -> str:
        """Start a long-lived teammate worker pool that claims runnable tasks concurrently."""
        try:
            result = service.start(_validate_teammates(teammates))
        except ValueError as exc:
            return build_tool_error("start_agent_team", str(exc))

        return build_tool_success("start_agent_team", **result)

    @tool(args_schema=CreateTasksAndStartAgentTeamInputSchema)
    def create_tasks_and_start_agent_team_tool(tasks: list, teammates: list) -> str:
        """Create a batch of tasks and immediately start a teammate team to work on them in parallel."""
        try:
            result = service.create_tasks_and_start(tasks, _validate_teammates(teammates))
        except ValueError as exc:
            return build_tool_error("create_tasks_and_start_agent_team", str(exc))

        return build_tool_success("create_tasks_and_start_agent_team", **result)

    @tool
    def stop_agent_team_tool() -> str:
        """Stop the currently running teammate team."""
        result = service.stop()
        return build_tool_success("stop_agent_team", **result)

    @tool
    def list_agent_team_tool() -> str:
        """Inspect the current teammate team status."""
        result = service.list()
        return build_tool_success("list_agent_team", **result)

    @tool(args_schema=CollectAgentTeamEventsInputSchema)
    def collect_agent_team_events_tool(limit: int = 20, clear: bool = False) -> str:
        """Explicitly collect updates addressed to the main agent from the running teammate team."""
        result = service.collect_events(limit=limit, clear=clear)
        return build_tool_success("collect_agent_team_events", **result)

    @tool(args_schema=AckAgentTeamEventsInputSchema)
    def ack_agent_team_events_tool(event_ids: list[int]) -> str:
        """Acknowledge main-agent team updates after they have been processed."""
        try:
            result = service.ack_main_updates(event_ids)
        except ValueError as exc:
            return build_tool_error("ack_agent_team_events", str(exc))

        return build_tool_success("ack_agent_team_events", **result)

    @tool(args_schema=SendAgentTeamMessageInputSchema)
    def send_agent_team_message_tool(
        recipient: str,
        message: str,
        related_task_id: int | None = None,
    ) -> str:
        """Send a direct message to another teammate or the main agent."""
        try:
            result = service.send_message(
                recipient=recipient,
                message=message,
                related_task_id=related_task_id,
            )
        except ValueError as exc:
            return build_tool_error("send_agent_team_message", str(exc))

        return build_tool_success("send_agent_team_message", **result)

    @tool(args_schema=CollectAgentTeamInboxInputSchema)
    def collect_agent_team_inbox_tool(limit: int = 20, clear: bool = True) -> str:
        """Collect the current actor inbox inside the agent team collaboration channel."""
        try:
            result = service.collect_inbox(limit=limit, clear=clear)
        except ValueError as exc:
            return build_tool_error("collect_agent_team_inbox", str(exc))

        return build_tool_success("collect_agent_team_inbox", **result)

    return [
        start_agent_team_tool,
        create_tasks_and_start_agent_team_tool,
        stop_agent_team_tool,
        list_agent_team_tool,
        collect_agent_team_events_tool,
        ack_agent_team_events_tool,
        send_agent_team_message_tool,
        collect_agent_team_inbox_tool,
    ]


def create_team_comm_tools(service: AgentTeamServicePort) -> list[Tool]:
    """创建 teammate 在子 agent 中使用的协作通信工具。"""

    @tool(args_schema=SendAgentTeamMessageInputSchema)
    def send_agent_team_message_tool(
        recipient: str,
        message: str,
        related_task_id: int | None = None,
    ) -> str:
        """Send a direct message to another teammate or the main agent."""
        try:
            result = service.send_message(
                recipient=recipient,
                message=message,
                related_task_id=related_task_id,
            )
        except ValueError as exc:
            return build_tool_error("send_agent_team_message", str(exc))

        return build_tool_success("send_agent_team_message", **result)

    @tool(args_schema=CollectAgentTeamInboxInputSchema)
    def collect_agent_team_inbox_tool(limit: int = 20, clear: bool = True) -> str:
        """Collect the current actor inbox inside the agent team collaboration channel."""
        try:
            result = service.collect_inbox(limit=limit, clear=clear)
        except ValueError as exc:
            return build_tool_error("collect_agent_team_inbox", str(exc))

        return build_tool_success("collect_agent_team_inbox", **result)

    return [send_agent_team_message_tool, collect_agent_team_inbox_tool]
