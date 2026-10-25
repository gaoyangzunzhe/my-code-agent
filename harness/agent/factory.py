from __future__ import annotations

from typing import Any

from harness.agent.subagent_spawn import SubagentExecutorService
from harness.agent.team import AgentTeamService
from harness.config.settings import AgentConfig
from harness.models.client import LLMClient, create_client_from_config
from harness.tools.registry import get_registered_tools


def create_agent_components(
    config: AgentConfig,
    *,
    client: LLMClient | None = None,
) -> dict[str, Any]:
    """组装 agent 运行组件；供嵌入方与测试直接使用。

    返回 model client、工具列表以及注入到工具中的服务能力。
    """

    resolved_client = client or create_client_from_config(config.model)
    executor = SubagentExecutorService()
    team_service = AgentTeamService()
    tools = get_registered_tools(executor=executor, team_service=team_service)
    return {
        "client": resolved_client,
        "tools": tools,
        "executor": executor,
        "team_service": team_service,
    }
