from __future__ import annotations

from harness.protocol.events import AgentEvent


def actor_prefix(event: AgentEvent) -> str:
    if event.actor_kind == "main":
        return "agent"
    if event.actor_kind == "subagent":
        return "subagent"
    return event.actor_name or event.actor_kind


class CliRenderer:
    """把 harness 结构化事件渲染成当前 CLI 的终端样式。"""

    def __init__(self) -> None:
        self._in_assistant_line = False

    def handle_event(self, event: AgentEvent) -> None:
        from cli.style import print_color_prefix, red_text, yellow_text

        event_type = event.type
        payload = event.payload

        if event_type == "assistant_message_started":
            print_color_prefix("assistant> ", "", "", end="", flush=True)
            self._in_assistant_line = True
            return

        if event_type == "assistant_text_delta":
            if self._in_assistant_line:
                print(str(payload.get("text", "")), end="", flush=True)
            return

        if event_type == "assistant_message_completed":
            if self._in_assistant_line:
                print()
                self._in_assistant_line = False
            return

        if event_type == "tool_started":
            message = str(payload.get("message") or "")
            print_color_prefix(f"{actor_prefix(event)}> ", "cyan", message)
            return

        if event_type == "context_compacted":
            suffix = "轮内" if payload.get("in_turn") else ""
            print_color_prefix(
                f"{actor_prefix(event)}> ",
                "cyan",
                f"已执行{suffix}上下文压缩: {payload.get('compact_name', '')}",
            )
            return

        if event_type == "subagent_started":
            print_color_prefix("agent> ", "cyan", str(payload.get("message", "")))
            return

        if event_type == "subagent_finished":
            status_text = "完成" if payload.get("success") else "失败"
            print_color_prefix(
                "agent> ",
                "cyan",
                f"{payload.get('name', '')} {status_text}",
            )
            return

        if event_type == "agent_team_updated":
            if payload.get("update_type") == "teammate_task_started":
                print_color_prefix(
                    "agent> ",
                    "cyan",
                    f"teammate {payload.get('teammate', '')} started task "
                    f"#{payload.get('task_id', '')} {payload.get('subject', '')}",
                )
            return

        if event_type == "background_task_started":
            print_color_prefix(
                "agent> ",
                "cyan",
                f"后台任务已启动 #{payload.get('task_id', '')}: {payload.get('command', '')}",
            )
            return

        if event_type == "tasks_changed":
            self._render_tasks_changed(payload, yellow_text)
            return

        if event_type == "memory_updated":
            print_color_prefix("agent> ", "yellow", "已更新记忆索引。")
            return

        if event_type == "security_decision":
            if payload.get("code") in {"user_denied", "dangerous_command_blocked", "read_only_instruction_file", "dangerous_retry_blocked"}:
                print(red_text(f"security> {payload.get('message', '')}"))
            return

        if event_type == "warning":
            print(yellow_text(f"agent> 警告: {payload.get('message', '')}"))
            return

    def _render_tasks_changed(self, payload, yellow_text) -> None:
        change = payload.get("change")
        if change == "todo_write":
            todos = payload.get("todos", [])
            print(yellow_text("当前todo列表"))
            if not todos:
                print(yellow_text("(空)"))
                return
            for item in todos:
                description, status = next(iter(item.items()))
                if status == "pending":
                    print(f"[ ] {description}")
                elif status == "in_progress":
                    print(f"[▸] {description}")
                else:
                    print(f"[✓] {description}")
            return

        if change == "task_listed":
            tasks = payload.get("tasks", [])
            print(yellow_text("当前task列表"))
            if not tasks:
                print(yellow_text("(空)"))
                return
            for task in tasks:
                status = task.get("status")
                marker = "○" if status == "pending" else "●" if status == "in_progress" else "✓"
                print(f"{marker} #{task.get('id')} {task.get('subject')}")
            return

        if change == "task_completed":
            tasks = payload.get("tasks", [])
            subject = tasks[0].get("subject") if tasks else ""
            print(yellow_text(f"完成任务 {subject}"))
            unblocked = payload.get("unblocked_tasks", [])
            if unblocked:
                print(yellow_text("解锁任务"))
                for task in unblocked:
                    print(f"○ #{task.get('id')} {task.get('subject')}")
            return

        if change == "task_deleted":
            tasks = payload.get("tasks", [])
            subject = tasks[0].get("subject") if tasks else ""
            print(yellow_text(f"删除任务 {subject}"))
            return
