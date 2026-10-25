from __future__ import annotations

from pydantic import BaseModel, Field

from harness.schema.agent_team_schema import AgentTeammateConfigSchema


class AgentTeamTaskDraftSchema(BaseModel):
    subject: str = Field(..., description="任务标题。")
    description: str = Field(..., description="任务详细描述。")
    blockedBy: list[int] = Field(
        default_factory=list,
        description="依赖任务 id 列表。",
    )


class CreateTasksAndStartAgentTeamInputSchema(BaseModel):
    tasks: list[AgentTeamTaskDraftSchema] = Field(
        ...,
        min_length=1,
        description="需要先创建的一组任务。",
    )
    teammates: list[AgentTeammateConfigSchema] = Field(
        ...,
        min_length=1,
        description="随后要启动的一组 teammate agents。",
    )


class SendAgentTeamMessageInputSchema(BaseModel):
    recipient: str = Field(
        ...,
        description="消息接收者，可为 main 或某个 teammate 名称。",
    )
    message: str = Field(..., min_length=1, description="要发送的消息内容。")
    related_task_id: int | None = Field(
        default=None,
        description="相关 task id，可选。",
    )


class CollectAgentTeamInboxInputSchema(BaseModel):
    limit: int = Field(
        default=20,
        ge=1,
        le=200,
        description="最多收集多少条消息。",
    )
    clear: bool = Field(
        default=True,
        description="读取后是否清空这些消息。",
    )


class AckAgentTeamEventsInputSchema(BaseModel):
    event_ids: list[int] = Field(
        ...,
        min_length=1,
        description="已经处理完成的 agent team 事件 id 列表。",
    )
