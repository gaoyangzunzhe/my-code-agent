from __future__ import annotations

import threading
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from typing import Any


@dataclass(frozen=True)
class AgentEvent:
    """harness 对宿主发布的结构化运行事件。

    CLI、桌面程序等宿主通过订阅事件完成展示；核心模块不直接写终端。
    """

    type: str
    run_id: str
    actor_kind: str
    actor_name: str | None = None
    step: int | None = None
    payload: Mapping[str, Any] = field(default_factory=dict)


EventHandler = Callable[[AgentEvent], None]


class EventDispatcher:
    """把事件分发给宿主回调；回调异常不会向上传播。"""

    def __init__(self, run_id: str) -> None:
        self._run_id = run_id
        self._handler: EventHandler | None = None
        self._warnings: list[str] = []
        self._lock = threading.Lock()

    @property
    def run_id(self) -> str:
        return self._run_id

    def set_handler(self, handler: EventHandler | None) -> None:
        with self._lock:
            self._handler = handler

    def emit(
        self,
        event_type: str,
        *,
        actor_kind: str = "main",
        actor_name: str | None = None,
        step: int | None = None,
        payload: Mapping[str, Any] | None = None,
    ) -> None:
        with self._lock:
            handler = self._handler
        if handler is None:
            return

        event = AgentEvent(
            type=event_type,
            run_id=self._run_id,
            actor_kind=actor_kind,
            actor_name=actor_name,
            step=step,
            payload=payload or {},
        )
        try:
            handler(event)
        except Exception as exc:  # pragma: no cover - 宿主回调问题不应影响运行
            warning = f"event_handler_failed: {exc}"
            with self._lock:
                if warning not in self._warnings:
                    self._warnings.append(warning)

    def drain_warnings(self) -> list[str]:
        with self._lock:
            warnings = list(self._warnings)
            self._warnings.clear()
        return warnings


def emit_event(
    event_type: str,
    *,
    step: int | None = None,
    payload: Mapping[str, Any] | None = None,
) -> None:
    """从任意 harness 模块发布事件；没有运行上下文或 dispatcher 时静默跳过。"""

    try:
        from harness.runtime.context import get_runtime_context

        context = get_runtime_context()
        dispatcher = getattr(context, "event_dispatcher", None)
        if dispatcher is None:
            return
        dispatcher.emit(
            event_type,
            actor_kind=context.actor_kind,
            actor_name=context.actor_name,
            step=step,
            payload=payload,
        )
    except Exception:  # pragma: no cover - 事件发布永远不应中断主流程
        return
