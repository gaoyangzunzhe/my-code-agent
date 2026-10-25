from __future__ import annotations

from harness.agent.team import (
    build_agent_team_notification_message,
    collect_agent_team_main_updates,
)
from harness.protocol.messages import BaseMessage
from harness.runtime.background import (
    build_background_notification_message,
    collect_completed_background_tasks,
)


def append_runtime_notifications(messages: list[BaseMessage]) -> None:
    """收集后台任务与 agent team 的完成通知，注入下一轮消息上下文。"""

    background_notifications = collect_completed_background_tasks()
    background_message = build_background_notification_message(
        background_notifications
    )
    if background_message is not None:
        messages.append(background_message)

    team_updates = collect_agent_team_main_updates()
    team_message = build_agent_team_notification_message(team_updates)
    if team_message is not None:
        messages.append(team_message)
