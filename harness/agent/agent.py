from __future__ import annotations

import shutil
import threading
from collections.abc import Callable, Mapping, Sequence
from pathlib import Path
from typing import Any

from harness.config.settings import AgentConfig
from harness.models.client import LLMClient, create_client_from_config
from harness.protocol.events import AgentEvent, EventDispatcher
from harness.protocol.runs import RunError, RunResult
from harness.protocol.messages import HumanMessage
from harness.protocol.serialization import (
    extract_text_content,
    normalize_messages,
    serialize_message,
)
from harness.runtime.background import BackgroundTaskManager
from harness.runtime.context import (
    RuntimeContext,
    restore_runtime_context,
    use_runtime_context,
)
from harness.agent.prompts import build_system
from harness.agent.subagent_spawn import SubagentExecutorService
from harness.agent.team import AgentTeamService
from harness.security.confirmation import ConfirmationRequest
from harness.security import reset_dangerous_command_retry_state


class Agent:
    """本地自研 agent 的公共入口；CLI 与桌面程序共用。

    - 调用方持有对话历史，通过 run(prompt, history=...) 推进；
    - 事件通过 event_handler 回调发布；安全确认通过 confirmation_handler 完成，
      未配置时默认拒绝需要确认的操作；
    - 同一 Agent 不允许并发 run()；不同 Agent 的后台任务与 team 状态相互隔离。
    """

    def __init__(
        self,
        config: AgentConfig,
        *,
        client: LLMClient | None = None,
        event_handler: Callable[[AgentEvent], None] | None = None,
        confirmation_handler: Callable[[ConfirmationRequest], bool] | None = None,
    ) -> None:
        if config.max_steps <= 0:
            raise ValueError("max_steps_must_be_positive")

        workspace = Path(config.workspace_dir).expanduser().resolve(strict=False)
        if not workspace.exists() or not workspace.is_dir():
            raise ValueError("workspace_not_found")

        self._config = config
        self._client = client or create_client_from_config(config.model)
        self._event_handler = event_handler
        self._confirmation_handler = confirmation_handler
        self._background_manager = BackgroundTaskManager()
        self._team_service = AgentTeamService()
        self._executor_service = SubagentExecutorService()
        self._run_lock = threading.Lock()
        self._closed = False

    def run(
        self,
        prompt: str,
        *,
        history: Sequence[Mapping[str, Any]] | None = None,
    ) -> RunResult:
        if self._closed:
            raise ValueError("agent_closed")
        if not self._run_lock.acquire(blocking=False):
            return RunResult(
                ok=False,
                reply="",
                steps=0,
                messages=[dict(item) for item in (history or [])],
                error=RunError(
                    code="agent_run_already_active",
                    message="同一 Agent 不允许并发执行 run()。",
                ),
            )

        dispatcher = EventDispatcher(run_id="")
        if self._event_handler is not None:
            dispatcher.set_handler(self._event_handler)

        context = RuntimeContext(
            workspace_root=None,
            working_directory=None,
            actor_kind="main",
            run_id=dispatcher.run_id,
            event_dispatcher=dispatcher,
            confirmation_handler=self._confirmation_handler,
            model_client=self._client,
            data_dir=self._config.resolved_data_dir(),
            skill_dirs=tuple(self._config.skill_dirs),
            background_manager=self._background_manager,
            team_service=self._team_service,
            subagent_executor=self._executor_service,
        )

        token = use_runtime_context(context)
        steps = 0
        try:
            reset_dangerous_command_retry_state()
            _migrate_legacy_data(context.data_dir)

            serialized_history = [dict(item) for item in (history or [])]
            messages = normalize_messages(
                {"messages": serialized_history}, default_system_prompt="(system)"
            )
            messages.append(HumanMessage(content=prompt))

            payload: dict[str, Any] = {
                "messages": [serialize_message(m) for m in messages],
                "workspace_dir": str(self._config.workspace_dir),
                "max_steps": self._config.max_steps,
            }
            if self._config.working_directory is not None:
                payload["working_directory"] = str(self._config.working_directory)

            from harness.runtime.runner import agent_loop

            dispatcher.emit(
                "run_started",
                payload={"workspace": str(self._config.workspace_dir)},
            )
            loop_result = agent_loop(payload)
            steps = int(loop_result.get("steps") or 0)

            warnings = dispatcher.drain_warnings()
            if loop_result.get("ok"):
                result = RunResult(
                    ok=True,
                    reply=str(loop_result.get("reply", "")),
                    steps=steps,
                    messages=loop_result.get("messages", []),
                    warnings=warnings,
                )
                dispatcher.emit("run_completed", step=steps, payload={"ok": True})
                return result

            result = RunResult(
                ok=False,
                reply="",
                steps=steps,
                messages=loop_result.get("messages", []),
                error=RunError(
                    code=str(loop_result.get("error", "agent_run_failed")),
                    message=str(loop_result.get("message") or loop_result.get("error") or ""),
                ),
                warnings=warnings,
            )
            dispatcher.emit(
                "run_failed",
                step=steps,
                payload={"code": result.error.code, "message": result.error.message},
            )
            return result
        except Exception as exc:
            warnings = dispatcher.drain_warnings()
            dispatcher.emit(
                "run_failed",
                payload={"code": "agent_run_failed", "message": str(exc)},
            )
            return RunResult(
                ok=False,
                reply=extract_text_content(str(exc)),
                steps=steps,
                messages=[dict(item) for item in (history or [])],
                error=RunError(code="agent_run_failed", message=str(exc)),
                warnings=warnings,
            )
        finally:
            restore_runtime_context(token)
            self._run_lock.release()

    def close(self) -> None:
        if self._closed:
            return
        self._closed = True
        try:
            snapshot = self._team_service.stop()
            del snapshot
        except Exception:
            pass


def _migrate_legacy_data(data_dir: Path | None) -> None:
    """一次性迁移旧源码目录中的 task 数据库；幂等，不删除旧文件。"""

    if data_dir is None:
        return
    try:
        package_root = Path(__file__).resolve().parent.parent.parent
        legacy_db = package_root / "database" / "tasks.db"
        new_dir = data_dir / "tasks"
        new_db = new_dir / "tasks.db"
        if legacy_db.exists() and not new_db.exists():
            new_dir.mkdir(parents=True, exist_ok=True)
            shutil.copy2(legacy_db, new_db)
    except Exception:
        # 迁移失败不阻断运行。
        pass
