from __future__ import annotations

from utils.tool import tool

from agent_team.runtime import (
    ack_agent_team_main_updates,
    collect_agent_team_events,
    collect_current_agent_team_inbox,
    create_tasks_and_start_agent_team,
    list_agent_team,
    send_agent_team_message,
    start_agent_team,
    stop_agent_team,
)
from protocol.tool_protocol import build_tool_error, build_tool_success
from schema.agent_team_extra_schema import (
    AckAgentTeamEventsInputSchema,
    CollectAgentTeamInboxInputSchema,
    CreateTasksAndStartAgentTeamInputSchema,
    SendAgentTeamMessageInputSchema,
)
from schema.agent_team_schema import (
    AgentTeammateConfigSchema,
    CollectAgentTeamEventsInputSchema,
    StartAgentTeamInputSchema,
)


@tool(args_schema=StartAgentTeamInputSchema)
def start_agent_team_tool(
    teammates: list[AgentTeammateConfigSchema | dict],
) -> str:
    """Start a long-lived teammate worker pool that claims runnable tasks concurrently."""
    try:
        result = start_agent_team(
            [
                item
                if isinstance(item, AgentTeammateConfigSchema)
                else AgentTeammateConfigSchema.model_validate(item)
                for item in teammates
            ]
        )
    except ValueError as exc:
        return build_tool_error("start_agent_team", str(exc))

    return build_tool_success("start_agent_team", **result)


@tool(args_schema=CreateTasksAndStartAgentTeamInputSchema)
def create_tasks_and_start_agent_team_tool(
    tasks: list,
    teammates: list,
) -> str:
    """Create a batch of tasks and immediately start a teammate team to work on them in parallel."""
    try:
        result = create_tasks_and_start_agent_team(
            tasks,
            [
                item
                if isinstance(item, AgentTeammateConfigSchema)
                else AgentTeammateConfigSchema.model_validate(item)
                for item in teammates
            ],
        )
    except ValueError as exc:
        return build_tool_error("create_tasks_and_start_agent_team", str(exc))

    return build_tool_success("create_tasks_and_start_agent_team", **result)


@tool
def stop_agent_team_tool() -> str:
    """Stop the currently running teammate team."""
    result = stop_agent_team()
    return build_tool_success("stop_agent_team", **result)


@tool
def list_agent_team_tool() -> str:
    """Inspect the current teammate team status."""
    result = list_agent_team()
    return build_tool_success("list_agent_team", **result)


@tool(args_schema=CollectAgentTeamEventsInputSchema)
def collect_agent_team_events_tool(limit: int = 20, clear: bool = False) -> str:
    """Explicitly collect updates addressed to the main agent from the running teammate team."""
    result = collect_agent_team_events(limit=limit, clear=clear)
    return build_tool_success("collect_agent_team_events", **result)


@tool(args_schema=AckAgentTeamEventsInputSchema)
def ack_agent_team_events_tool(event_ids: list[int]) -> str:
    """Acknowledge main-agent team updates after they have been processed."""
    try:
        result = ack_agent_team_main_updates(event_ids)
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
        result = send_agent_team_message(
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
        result = collect_current_agent_team_inbox(limit=limit, clear=clear)
    except ValueError as exc:
        return build_tool_error("collect_agent_team_inbox", str(exc))

    return build_tool_success("collect_agent_team_inbox", **result)
