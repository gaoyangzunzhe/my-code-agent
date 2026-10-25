from __future__ import annotations

from dataclasses import dataclass

from harness.runtime.context import get_runtime_context

READ_ONLY_RULE_FILE_NAMES = {"agent.md", "agents.md"}


@dataclass(frozen=True)
class ConfirmationRequest:
    reason: str
    message: str
    command: str | None = None
    path: str | None = None
    operation: str | None = None
    actor_kind: str = "main"
    actor_name: str | None = None


def has_confirmation_handler() -> bool:
    return get_runtime_context().confirmation_handler is not None


def request_confirmation(request: ConfirmationRequest) -> bool:
    """通过运行上下文中宿主注入的确认处理器完成确认。

    未配置处理器时按拒绝处理（deny-by-default），保证桌面宿主不会被
    标准输入阻塞。
    """

    context = get_runtime_context()
    handler = context.confirmation_handler
    if handler is None:
        _emit_security_decision(request, allowed=False, code="confirmation_unavailable")
        return False

    try:
        confirmed = bool(handler(request))
    except Exception as exc:  # pragma: no cover - 宿主回调问题按拒绝处理
        _emit_security_decision(
            request, allowed=False, code="confirmation_handler_failed", detail=str(exc)
        )
        return False

    _emit_security_decision(
        request, allowed=confirmed, code="user_confirmed" if confirmed else "user_denied"
    )
    return confirmed


def _emit_security_decision(
    request: ConfirmationRequest,
    *,
    allowed: bool,
    code: str,
    detail: str | None = None,
) -> None:
    from harness.protocol.events import emit_event

    payload: dict[str, object] = {
        "allowed": allowed,
        "code": code,
        "reason": request.reason,
        "message": request.message,
    }
    if request.command is not None:
        payload["command"] = request.command
    if request.path is not None:
        payload["path"] = request.path
    if detail:
        payload["detail"] = detail
    emit_event("security_decision", payload=payload)
