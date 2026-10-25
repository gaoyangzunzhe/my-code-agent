from __future__ import annotations

import tempfile
import threading
import time
import unittest
from pathlib import Path

from harness import Agent, AgentConfig, ModelConfig
from harness.models.client import LLMClient
from harness.protocol.messages import AIMessage, AIMessageChunk
from harness.runtime.context import (
    RuntimeContext,
    clone_runtime_context,
    restore_runtime_context,
    use_runtime_context,
)
from harness.security import validate_command_security
from harness.tasks.store import (
    create_task,
    ensure_task_database,
    get_task_database_path,
    list_tasks,
)


class FakeClient(LLMClient):
    """两轮流式响应：第一轮工具调用，第二轮文本结束。"""

    def __init__(self) -> None:
        self.calls = 0

    def bind_tools(self, tools):
        return self

    def stream(self, messages):
        self.calls += 1
        if self.calls == 1:
            yield AIMessageChunk(
                content="",
                tool_calls=[
                    {
                        "index": 0,
                        "id": "call_1",
                        "name": "get_working_directory_tool",
                        "arguments": "{}",
                    }
                ],
            )
        else:
            yield AIMessageChunk(content="done")

    def invoke(self, messages):
        return AIMessage(content="{}")


class AgentPublicApiTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = Path(tempfile.mkdtemp())
        self._token = use_runtime_context(RuntimeContext())

    def tearDown(self) -> None:
        restore_runtime_context(self._token)

    def _make_agent(self, **kwargs) -> Agent:
        return Agent(
            AgentConfig(
                workspace_dir=self._tmp,
                data_dir=self._tmp / "data",
                model=ModelConfig(),
            ),
            client=FakeClient(),
            **kwargs,
        )

    def test_run_with_tool_call_then_text(self) -> None:
        events = []
        agent = self._make_agent(event_handler=events.append)
        result = agent.run("hi")
        self.assertTrue(result.ok)
        self.assertEqual(result.reply, "done")
        self.assertGreaterEqual(result.steps, 2)
        event_types = [event.type for event in events]
        self.assertIn("run_started", event_types)
        self.assertIn("tool_started", event_types)
        self.assertIn("tool_finished", event_types)
        self.assertIn("run_completed", event_types)

    def test_history_is_not_mutated(self) -> None:
        agent = self._make_agent()
        history = [{"role": "user", "content": "x"}]
        snapshot = [dict(item) for item in history]
        agent.run("hi", history=history)
        self.assertEqual(history, snapshot)

    def test_concurrent_run_is_rejected(self) -> None:
        entered = threading.Event()
        release = threading.Event()

        class HoldClient(LLMClient):
            def __init__(self) -> None:
                pass

            def bind_tools(self, tools):
                return self

            def stream(self, messages):
                entered.set()
                release.wait(10)
                yield AIMessageChunk(content="held")

            def invoke(self, messages):
                return AIMessage(content="{}")

        agent = Agent(
            AgentConfig(
                workspace_dir=self._tmp,
                data_dir=self._tmp / "data-hold",
                model=ModelConfig(),
            ),
            client=HoldClient(),
        )
        holder: dict[str, object] = {}

        def run_hold() -> None:
            holder["result"] = agent.run("hold")

        thread = threading.Thread(target=run_hold)
        thread.start()
        self.assertTrue(entered.wait(5))
        time.sleep(0.1)
        blocked = agent.run("blocked")
        release.set()
        thread.join()
        self.assertFalse(blocked.ok)
        self.assertEqual(blocked.error.code, "agent_run_already_active")
        self.assertTrue(holder["result"].ok)

    def test_agent_state_isolation(self) -> None:
        first = self._make_agent()
        second = self._make_agent()
        self.assertIsNot(first._background_manager, second._background_manager)
        self.assertIsNot(first._team_service, second._team_service)

    def test_closed_agent_rejects_run(self) -> None:
        agent = self._make_agent()
        agent.close()
        with self.assertRaises(ValueError):
            agent.run("x")


class SecurityDecisionTests(unittest.TestCase):
    def setUp(self) -> None:
        self._token = use_runtime_context(RuntimeContext())

    def tearDown(self) -> None:
        restore_runtime_context(self._token)

    def test_missing_confirmation_handler_denies(self) -> None:
        allowed, code, _ = validate_command_security("rm -rf node_modules")
        self.assertFalse(allowed)
        self.assertEqual(code, "confirmation_unavailable")

    def test_confirmation_handler_allows_and_rejects(self) -> None:
        calls: list[str] = []
        context = RuntimeContext(
            confirmation_handler=lambda request: calls.append(request.reason) or True
        )
        token = use_runtime_context(context)
        try:
            allowed, code, _ = validate_command_security("git reset --hard")
            self.assertTrue(allowed)
            self.assertEqual(calls, ["risky_command"])
        finally:
            restore_runtime_context(token)

        context = RuntimeContext(confirmation_handler=lambda request: False)
        token = use_runtime_context(context)
        try:
            allowed, code, _ = validate_command_security("git reset --hard")
            self.assertFalse(allowed)
            self.assertEqual(code, "user_denied")
        finally:
            restore_runtime_context(token)

    def test_absolute_forbidden_never_confirms(self) -> None:
        context = RuntimeContext(confirmation_handler=lambda request: True)
        token = use_runtime_context(context)
        try:
            allowed, code, _ = validate_command_security("rm -rf /")
            self.assertFalse(allowed)
            self.assertEqual(code, "dangerous_command_blocked")
        finally:
            restore_runtime_context(token)


class TaskStorageTests(unittest.TestCase):
    def test_database_uses_data_dir(self) -> None:
        tmp = Path(tempfile.mkdtemp())
        context = RuntimeContext(data_dir=tmp / "custom")
        token = use_runtime_context(context)
        try:
            ensure_task_database()
            create_task("subject", "description", [])
            self.assertTrue(str(get_task_database_path()).startswith(str(tmp / "custom")))
            self.assertEqual(len(list_tasks()), 1)
        finally:
            restore_runtime_context(token)

    def test_context_clone_keeps_services(self) -> None:
        client = FakeClient()
        handler = lambda request: True
        context = RuntimeContext(model_client=client, confirmation_handler=handler)
        cloned = clone_runtime_context(context)
        self.assertIs(cloned.model_client, client)
        self.assertIs(cloned.confirmation_handler, handler)


if __name__ == "__main__":
    unittest.main()
