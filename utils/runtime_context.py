from __future__ import annotations

from contextvars import ContextVar
from dataclasses import dataclass, field
from pathlib import Path


@dataclass
class ValidationState:
    modified_files: set[str] = field(default_factory=set)
    validation_required: bool = False
    validation_requested: bool = False
    validation_attempted: bool = False
    validation_passed: bool = False


@dataclass
class RuntimeContext:
    workspace_root: Path | None = None
    working_directory: Path | None = None
    actor_kind: str = "main"
    actor_name: str | None = None
    dangerous_retry_target: str | None = None
    dangerous_retry_count: int = 0
    validation_state: ValidationState = field(default_factory=ValidationState)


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
    )
