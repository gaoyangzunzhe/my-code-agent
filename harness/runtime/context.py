from __future__ import annotations

import uuid
from contextvars import ContextVar
from dataclasses import dataclass, field
from pathlib import Path
from typing import TYPE_CHECKING, Any, Callable

if TYPE_CHECKING:
    from harness.models.client import LLMClient
    from harness.protocol.events import EventDispatcher


@dataclass
class ValidationState:
    modified_files: set[str] = field(default_factory=set)
    validation_required: bool = False
    validation_requested: bool = False
    validation_attempted: bool = False
    validation_passed: bool = False


@dataclass
class TodoState:
    items: list[dict[str, str]] = field(default_factory=list)


@dataclass
class RuntimeContext:
    """一次 agent 运行及其派生线程共享的运行上下文。

    通过 ContextVar 传递；新线程必须显式 clone 后 set。
    服务引用（dispatcher / manager / client）在克隆时保留同一实例，
    可变运行状态按 actor 隔离。
    """

    workspace_root: Path | None = None
    working_directory: Path | None = None
    actor_kind: str = "main"
    actor_name: str | None = None
    dangerous_retry_target: str | None = None
    dangerous_retry_count: int = 0
    validation_state: ValidationState = field(default_factory=ValidationState)
    run_id: str = field(default_factory=lambda: uuid.uuid4().hex)
    # 运行级服务，由 agent 组装层填充；克隆时共享实例。
    event_dispatcher: EventDispatcher | None = None
    confirmation_handler: Callable[[Any], bool] | None = None
    model_client: LLMClient | None = None
    data_dir: Path | None = None
    skill_dirs: tuple[Path, ...] = ()
    background_manager: Any = None
    team_service: Any = None
    subagent_executor: Any = None
    todo_state: TodoState = field(default_factory=TodoState)
    workspace_touched: bool = False


_runtime_context_var: ContextVar[RuntimeContext | None] = ContextVar(
    "runtime_context",
    default=None,
)


def create_runtime_context(
    *,
    workspace_root: Path | None = None,
    working_directory: Path | None = None,
    actor_kind: str = "main",
    actor_name: str | None = None,
) -> RuntimeContext:
    return RuntimeContext(
        workspace_root=workspace_root,
        working_directory=working_directory,
        actor_kind=actor_kind,
        actor_name=actor_name,
        validation_state=ValidationState(),
    )


def get_runtime_context() -> RuntimeContext:
    runtime_context = _runtime_context_var.get()
    if runtime_context is None:
        runtime_context = create_runtime_context()
        _runtime_context_var.set(runtime_context)
    return runtime_context


def set_runtime_context(runtime_context: RuntimeContext) -> RuntimeContext:
    _runtime_context_var.set(runtime_context)
    return runtime_context


def use_runtime_context(runtime_context: RuntimeContext) -> Any:
    """设置运行上下文并返回 token；调用方必须在 finally 中 restore。"""

    return _runtime_context_var.set(runtime_context)


def restore_runtime_context(token: Any) -> None:
    _runtime_context_var.reset(token)


def reset_runtime_context() -> RuntimeContext:
    runtime_context = create_runtime_context()
    _runtime_context_var.set(runtime_context)
    return runtime_context


def clone_runtime_context(
    runtime_context: RuntimeContext | None = None,
) -> RuntimeContext:
    source_context = runtime_context or get_runtime_context()
    return RuntimeContext(
        workspace_root=source_context.workspace_root,
        working_directory=source_context.working_directory,
        actor_kind=source_context.actor_kind,
        actor_name=source_context.actor_name,
        dangerous_retry_target=source_context.dangerous_retry_target,
        dangerous_retry_count=source_context.dangerous_retry_count,
        validation_state=ValidationState(
            modified_files=set(source_context.validation_state.modified_files),
            validation_required=source_context.validation_state.validation_required,
            validation_requested=source_context.validation_state.validation_requested,
            validation_attempted=source_context.validation_state.validation_attempted,
            validation_passed=source_context.validation_state.validation_passed,
        ),
        run_id=source_context.run_id,
        event_dispatcher=source_context.event_dispatcher,
        confirmation_handler=source_context.confirmation_handler,
        model_client=source_context.model_client,
        data_dir=source_context.data_dir,
        skill_dirs=source_context.skill_dirs,
        background_manager=source_context.background_manager,
        team_service=source_context.team_service,
        subagent_executor=source_context.subagent_executor,
        todo_state=TodoState(items=list(source_context.todo_state.items)),
        workspace_touched=source_context.workspace_touched,
    )
