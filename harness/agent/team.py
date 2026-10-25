from __future__ import annotations

import json
import threading
from dataclasses import dataclass, field
from typing import Any

from harness.protocol.messages import HumanMessage

from harness.schema.agent_team_extra_schema import AgentTeamTaskDraftSchema
from harness.schema.agent_team_schema import AgentTeammateConfigSchema
from harness.schema.subagent_schema import SubagentTaskSchema
from harness.tasks.store import (
    claim_next_available_task,
    complete_task,
    create_task,
    release_task,
)
from harness.protocol.events import emit_event
from harness.runtime.context import (
    RuntimeContext,
    clone_runtime_context,
    get_runtime_context,
    set_runtime_context,
)


TEAMMATE_SUMMARY_LIMIT = 5
TEAMMATE_IDLE_POLL_SECONDS = 0.5


@dataclass
class AgentTeammateState:
    name: str
    mode: str
    status: str = "idle"
    current_task_id: int | None = None
    completed_task_count: int = 0
    failed_task_count: int = 0
    recent_summaries: list[str] = field(default_factory=list)


@dataclass
class AgentTeamRuntime:
    teammates: dict[str, AgentTeammateState]
    parent_runtime_context: RuntimeContext
    team_status: str = "running"
    stop_event: threading.Event = field(default_factory=threading.Event)
    lock: threading.Lock = field(default_factory=threading.Lock)
    updates: list[dict[str, Any]] = field(default_factory=list)
    next_event_id: int = 1
    main_inflight_event_ids: set[int] = field(default_factory=set)
    failed_task_ids: set[int] = field(default_factory=set)
    threads: dict[str, threading.Thread] = field(default_factory=dict)


class _TeamState:
    """一个 Agent 实例持有的 agent team 运行状态。"""

    def __init__(self) -> None:
        self.runtime: AgentTeamRuntime | None = None
        self.lock = threading.Lock()


_DEFAULT_TEAM_STATE = _TeamState()


def _get_team_state() -> _TeamState:
    context = get_runtime_context()
    service = context.team_service
    if service is not None and hasattr(service, "state"):
        return service.state
    return _DEFAULT_TEAM_STATE


class AgentTeamService:
    """供工具层注入的团队服务适配器；方法绑定到当前上下文的团队状态。"""

    def __init__(self, state: _TeamState | None = None) -> None:
        self.state = state or _TeamState()

    def start(self, teammate_configs):
        return start_agent_team(teammate_configs)

    def create_tasks_and_start(self, task_drafts, teammate_configs):
        return create_tasks_and_start_agent_team(task_drafts, teammate_configs)

    def stop(self):
        return stop_agent_team()

    def list(self):
        return list_agent_team()

    def send_message(self, recipient, message, related_task_id=None):
        return send_agent_team_message(recipient, message, related_task_id)

    def collect_events(self, limit=20, clear=True):
        return collect_agent_team_events(limit=limit, clear=clear)

    def ack_main_updates(self, event_ids):
        return ack_agent_team_main_updates(event_ids)

    def collect_inbox(self, limit=20, clear=True):
        return collect_current_agent_team_inbox(limit=limit, clear=clear)


def _append_team_update(runtime: AgentTeamRuntime, update: dict[str, Any]) -> None:
    with runtime.lock:
        stored_update = dict(update)
        stored_update["event_id"] = runtime.next_event_id
        runtime.next_event_id += 1
        runtime.updates.append(stored_update)


def _collect_updates_for_recipient(
    runtime: AgentTeamRuntime,
    recipient: str,
    *,
    limit: int,
    clear: bool,
) -> list[dict[str, Any]]:
    with runtime.lock:
        selected_indexes: list[int] = []
        selected_updates: list[dict[str, Any]] = []

        for index, update in enumerate(runtime.updates):
            if update.get("recipient") != recipient:
                continue
            selected_indexes.append(index)
            selected_updates.append(update)
            if len(selected_updates) >= limit:
                break

        if clear and selected_indexes:
            index_set = set(selected_indexes)
            runtime.updates = [
                update
                for index, update in enumerate(runtime.updates)
                if index not in index_set
            ]

    return selected_updates


def _collect_main_updates_for_delivery(
    runtime: AgentTeamRuntime,
    *,
    limit: int,
) -> list[dict[str, Any]]:
    with runtime.lock:
        selected_updates: list[dict[str, Any]] = []

        for update in runtime.updates:
            if update.get("recipient") != "main":
                continue

            event_id = int(update.get("event_id", 0))
            if event_id in runtime.main_inflight_event_ids:
                continue

            runtime.main_inflight_event_ids.add(event_id)
            selected_updates.append(dict(update))
            if len(selected_updates) >= limit:
                break

    return selected_updates


def _remove_updates_by_event_ids(
    runtime: AgentTeamRuntime,
    event_ids: set[int],
) -> list[dict[str, Any]]:
    removed_updates: list[dict[str, Any]] = []

    with runtime.lock:
        remaining_updates: list[dict[str, Any]] = []
        for update in runtime.updates:
            event_id = int(update.get("event_id", 0))
            if event_id in event_ids:
                removed_updates.append(update)
                continue
            remaining_updates.append(update)

        runtime.updates = remaining_updates
        runtime.main_inflight_event_ids.difference_update(event_ids)

    return removed_updates


def _build_teammate_context_block(teammate: AgentTeammateState) -> str:
    if not teammate.recent_summaries:
        return ""

    lines = [
        "Recent task summaries you may use as local context:",
    ]
    for index, summary in enumerate(teammate.recent_summaries[-TEAMMATE_SUMMARY_LIMIT:], start=1):
        lines.append(f"{index}. {summary}")
    return "\n".join(lines)


def _all_teammate_threads_stopped(
    runtime: AgentTeamRuntime,
    *,
    exclude_thread: threading.Thread | None = None,
) -> bool:
    for thread in runtime.threads.values():
        if exclude_thread is not None and thread is exclude_thread:
            continue
        if thread.is_alive():
            return False
    return True


def _cleanup_runtime_if_stopped(
    runtime: AgentTeamRuntime,
    *,
    exclude_thread: threading.Thread | None = None,
) -> None:
    with _get_team_state().lock:
        if _get_team_state().runtime is not runtime:
            return
        if runtime.team_status == "stopping" and _all_teammate_threads_stopped(
            runtime,
            exclude_thread=exclude_thread,
        ):
            runtime.team_status = "stopped"
        if runtime.team_status != "stopped":
            return
        if not _all_teammate_threads_stopped(
            runtime,
            exclude_thread=exclude_thread,
        ):
            return
        if runtime.updates or runtime.main_inflight_event_ids:
            return
        _get_team_state().runtime = None


def _build_teammate_task(
    teammate: AgentTeammateState,
    task_id: int,
    subject: str,
    description: str,
) -> SubagentTaskSchema:
    context_block = _build_teammate_context_block(teammate)
    task_description = description.strip()
    if context_block:
        task_description = f"{context_block}\n\nCurrent new task:\n{task_description}"

    return SubagentTaskSchema(
        task_id=f"agent-team-{teammate.name}-{task_id}",
        name=subject,
        description=task_description,
        mode=teammate.mode,  # type: ignore[arg-type]
        expected_output="Return a concise completion summary and key evidence.",
        read_only=teammate.mode != "implement",
        agent_role="teammate",
        actor_name=teammate.name,
        enable_agent_team_tools=True,
    )


def _update_teammate_summary(teammate: AgentTeammateState, summary: str) -> None:
    normalized_summary = summary.strip()
    if not normalized_summary:
        return
    teammate.recent_summaries.append(normalized_summary)
    if len(teammate.recent_summaries) > TEAMMATE_SUMMARY_LIMIT:
        teammate.recent_summaries[:] = teammate.recent_summaries[-TEAMMATE_SUMMARY_LIMIT:]


def _build_task_completed_update(
    teammate: AgentTeammateState,
    task_id: int,
    subject: str,
    summary: str,
    findings: list[str],
    suggestions: list[str],
    related_files: list[str],
) -> dict[str, Any]:
    return {
        "type": "task_completed",
        "recipient": "main",
        "sender": teammate.name,
        "task_id": task_id,
        "subject": subject,
        "summary": summary,
        "findings": findings,
        "suggestions": suggestions,
        "related_files": related_files,
    }


def _build_task_failed_update(
    teammate: AgentTeammateState,
    task_id: int,
    subject: str,
    error: str,
) -> dict[str, Any]:
    return {
        "type": "task_failed",
        "recipient": "main",
        "sender": teammate.name,
        "task_id": task_id,
        "subject": subject,
        "error": error,
    }


def _run_teammate_worker(
    runtime: AgentTeamRuntime,
    teammate: AgentTeammateState,
) -> None:
    worker_context = clone_runtime_context(runtime.parent_runtime_context)
    worker_context.actor_kind = "teammate"
    worker_context.actor_name = teammate.name
    set_runtime_context(worker_context)

    from harness.agent.subagent import run_subagent_task

    try:
        while not runtime.stop_event.is_set():
            task = claim_next_available_task(
                teammate.name,
                excluded_task_ids=list(runtime.failed_task_ids),
            )
            if task is None:
                teammate.status = "idle"
                teammate.current_task_id = None
                runtime.stop_event.wait(TEAMMATE_IDLE_POLL_SECONDS)
                continue

            teammate.status = "running"
            teammate.current_task_id = int(task.id)
            emit_event(
                "agent_team_updated",
                payload={
                    "update_type": "teammate_task_started",
                    "teammate": teammate.name,
                    "task_id": int(task.id),
                    "subject": task.subject,
                },
            )

            subagent_task = _build_teammate_task(
                teammate,
                int(task.id),
                task.subject,
                task.description,
            )
            from harness.tools.agent_team import create_team_comm_tools

            comm_tools = create_team_comm_tools(
                AgentTeamService(_get_team_state())
            )
            result = run_subagent_task(subagent_task, team_comm_tools=comm_tools)

            if result.success:
                complete_task(int(task.id))
                teammate.completed_task_count += 1
                _update_teammate_summary(teammate, result.summary)
                _append_team_update(
                    runtime,
                    _build_task_completed_update(
                        teammate,
                        int(task.id),
                        task.subject,
                        result.summary,
                        result.findings,
                        result.suggestions,
                        result.related_files,
                    ),
                )
            else:
                release_task(int(task.id))
                teammate.failed_task_count += 1
                runtime.failed_task_ids.add(int(task.id))
                _append_team_update(
                    runtime,
                    _build_task_failed_update(
                        teammate,
                        int(task.id),
                        task.subject,
                        result.error or "teammate_task_failed",
                    ),
                )

            teammate.status = "idle"
            teammate.current_task_id = None
    finally:
        teammate.status = "stopped"
        teammate.current_task_id = None
        _cleanup_runtime_if_stopped(
            runtime,
            exclude_thread=threading.current_thread(),
        )


def _build_runtime_snapshot(runtime: AgentTeamRuntime) -> dict[str, Any]:
    pending_main_event_count = sum(
        1 for update in runtime.updates if update.get("recipient") == "main"
    )
    return {
        "running": runtime.team_status in {"running", "stopping"},
        "team_status": runtime.team_status,
        "stop_requested": runtime.team_status == "stopping",
        "accepting_new_tasks": runtime.team_status == "running",
        "pending_main_event_count": pending_main_event_count,
        "inflight_main_event_count": len(runtime.main_inflight_event_ids),
        "teammates": [
            {
                "name": teammate.name,
                "mode": teammate.mode,
                "status": teammate.status,
                "current_task_id": teammate.current_task_id,
                "completed_task_count": teammate.completed_task_count,
                "failed_task_count": teammate.failed_task_count,
                "recent_summaries": list(teammate.recent_summaries),
            }
            for teammate in runtime.teammates.values()
        ],
        "pending_event_count": len(runtime.updates),
        "failed_task_ids": sorted(runtime.failed_task_ids),
    }


def _ensure_team_runtime() -> AgentTeamRuntime:
    with _get_team_state().lock:
        runtime = _get_team_state().runtime
        if runtime is None:
            raise ValueError("agent_team_not_running")
        return runtime


def start_agent_team(
    teammate_configs: list[AgentTeammateConfigSchema],
) -> dict[str, Any]:
    with _get_team_state().lock:
        if _get_team_state().runtime is not None:
            if _get_team_state().runtime.team_status == "stopped":
                raise ValueError("agent_team_has_unacknowledged_updates")
            raise ValueError("agent_team_already_running")
        if len({config.name for config in teammate_configs}) != len(teammate_configs):
            raise ValueError("duplicate_teammate_name")

        teammate_states = {
            config.name: AgentTeammateState(
                name=config.name,
                mode=config.mode,
            )
            for config in teammate_configs
        }
        runtime = AgentTeamRuntime(
            teammates=teammate_states,
            parent_runtime_context=clone_runtime_context(),
        )

        for teammate in teammate_states.values():
            thread = threading.Thread(
                target=_run_teammate_worker,
                args=(runtime, teammate),
                daemon=True,
                name=f"agent_team_{teammate.name}",
            )
            runtime.threads[teammate.name] = thread
            thread.start()

        _get_team_state().runtime = runtime
        return _build_runtime_snapshot(runtime)


def create_tasks_and_start_agent_team(
    task_drafts: list[AgentTeamTaskDraftSchema],
    teammate_configs: list[AgentTeammateConfigSchema],
) -> dict[str, Any]:
    if not task_drafts:
        raise ValueError("empty_task_drafts")
    if not teammate_configs:
        raise ValueError("empty_teammates")
    if list_agent_team().get("running"):
        raise ValueError("agent_team_already_running")

    created_tasks = [
        create_task(task.subject, task.description, task.blockedBy)
        for task in task_drafts
    ]
    team_snapshot = start_agent_team(teammate_configs)
    return {
        "created_tasks": [task.model_dump() for task in created_tasks],
        "team": team_snapshot,
    }


def stop_agent_team() -> dict[str, Any]:
    with _get_team_state().lock:
        runtime = _get_team_state().runtime
        if runtime is None:
            return {
                "running": False,
                "team_status": "stopped",
                "stop_requested": False,
                "accepting_new_tasks": False,
                "pending_main_event_count": 0,
                "inflight_main_event_count": 0,
                "teammates": [],
                "pending_event_count": 0,
                "failed_task_ids": [],
            }

        runtime.team_status = "stopping"
        runtime.stop_event.set()
        threads = list(runtime.threads.values())

    for thread in threads:
        thread.join(timeout=3)

    snapshot = _build_runtime_snapshot(runtime)
    if _all_teammate_threads_stopped(runtime):
        runtime.team_status = "stopped"
        _cleanup_runtime_if_stopped(runtime)
        snapshot["running"] = False
        snapshot["team_status"] = "stopped"
        snapshot["stop_requested"] = False
        snapshot["accepting_new_tasks"] = False

    return snapshot


def list_agent_team() -> dict[str, Any]:
    with _get_team_state().lock:
        runtime = _get_team_state().runtime
        if runtime is None:
            return {
                "running": False,
                "team_status": "stopped",
                "stop_requested": False,
                "accepting_new_tasks": False,
                "pending_main_event_count": 0,
                "inflight_main_event_count": 0,
                "teammates": [],
                "pending_event_count": 0,
                "failed_task_ids": [],
            }
        return _build_runtime_snapshot(runtime)


def _get_current_actor_identity() -> tuple[str, str]:
    runtime_context = get_runtime_context()
    actor_kind = runtime_context.actor_kind or "main"
    actor_name = runtime_context.actor_name or ("main" if actor_kind == "main" else actor_kind)
    return actor_kind, actor_name


def send_agent_team_message(
    recipient: str,
    message: str,
    related_task_id: int | None = None,
) -> dict[str, Any]:
    runtime = _ensure_team_runtime()
    normalized_recipient = recipient.strip()
    if not normalized_recipient:
        raise ValueError("invalid_recipient")
    if normalized_recipient != "main" and normalized_recipient not in runtime.teammates:
        raise ValueError("recipient_not_found")

    actor_kind, actor_name = _get_current_actor_identity()
    update = {
        "type": "message",
        "recipient": normalized_recipient,
        "sender": actor_name,
        "sender_kind": actor_kind,
        "message": message.strip(),
        "related_task_id": related_task_id,
    }
    _append_team_update(runtime, update)
    return {
        "recipient": normalized_recipient,
        "sender": actor_name,
        "message": message.strip(),
        "related_task_id": related_task_id,
    }


def collect_current_agent_team_inbox(
    *,
    limit: int = 20,
    clear: bool = True,
) -> dict[str, Any]:
    runtime = _ensure_team_runtime()
    _actor_kind, actor_name = _get_current_actor_identity()
    updates = _collect_updates_for_recipient(
        runtime,
        actor_name,
        limit=limit,
        clear=clear,
    )
    return {
        "running": True,
        "recipient": actor_name,
        "items": updates,
        "count": len(updates),
        "remaining_event_count": len(runtime.updates),
    }


def collect_agent_team_events(
    *,
    limit: int = 20,
    clear: bool = True,
) -> dict[str, Any]:
    with _get_team_state().lock:
        runtime = _get_team_state().runtime
        if runtime is None:
            return {
                "running": False,
                "events": [],
                "count": 0,
            }

    if clear:
        updates = _collect_updates_for_recipient(
            runtime,
            "main",
            limit=limit,
            clear=True,
        )
        cleared_event_ids = {
            int(update.get("event_id", 0))
            for update in updates
            if update.get("event_id") is not None
        }
        if cleared_event_ids:
            with runtime.lock:
                runtime.main_inflight_event_ids.difference_update(cleared_event_ids)
    else:
        updates = _collect_updates_for_recipient(
            runtime,
            "main",
            limit=limit,
            clear=False,
        )
    return {
        "running": True,
        "events": updates,
        "count": len(updates),
        "remaining_event_count": len(runtime.updates),
    }


def collect_agent_team_main_updates(
    *,
    limit: int = 20,
) -> list[dict[str, Any]]:
    with _get_team_state().lock:
        runtime = _get_team_state().runtime
        if runtime is None:
            return []
    return _collect_main_updates_for_delivery(runtime, limit=limit)


def ack_agent_team_main_updates(
    event_ids: list[int],
) -> dict[str, Any]:
    runtime = _ensure_team_runtime()
    normalized_event_ids = {event_id for event_id in event_ids if event_id > 0}
    if not normalized_event_ids:
        raise ValueError("empty_event_ids")

    removed_updates = _remove_updates_by_event_ids(runtime, normalized_event_ids)
    acked_event_ids = [
        int(update.get("event_id", 0))
        for update in removed_updates
        if update.get("recipient") == "main"
    ]
    _cleanup_runtime_if_stopped(runtime)
    return {
        "acked_event_ids": acked_event_ids,
        "ack_count": len(acked_event_ids),
        "remaining_event_count": len(runtime.updates),
    }


def build_agent_team_notification_message(
    updates: list[dict[str, Any]],
) -> HumanMessage | None:
    if not updates:
        return None
    event_ids = [
        int(update.get("event_id", 0))
        for update in updates
        if update.get("event_id") is not None
    ]
    serialized_lines = [json.dumps(update, ensure_ascii=False) for update in updates]
    return HumanMessage(
        content=(
            "agent_team_updates_pending:\n"
            f"event_ids={event_ids}\n"
            "处理完这些更新后，请调用 `ack_agent_team_events_tool` 确认已处理。\n"
            + "\n".join(serialized_lines)
        )
    )
