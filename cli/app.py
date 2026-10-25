from __future__ import annotations

from pathlib import Path

from harness import Agent, AgentConfig
from harness.config.settings import ModelConfig


def main() -> None:
    from cli.arguments import parse_launch_args
    from cli.confirmation import create_terminal_confirmation_handler
    from cli.input import prompt_input
    from cli.renderer import CliRenderer
    from cli.style import print_color_prefix

    args = parse_launch_args()
    workspace_dir = Path(args.workspace_dir).resolve() if args.workspace_dir else Path.cwd().resolve()

    config = AgentConfig(
        workspace_dir=workspace_dir,
        working_directory=Path(args.working_directory).resolve() if args.working_directory else None,
        model=ModelConfig(),
    )

    renderer = CliRenderer()
    agent = Agent(
        config,
        event_handler=renderer.handle_event,
        confirmation_handler=create_terminal_confirmation_handler(),
    )

    print_color_prefix(
        "agent> ",
        "cyan",
        "输入你的要求。单行可直接回车发送，多行可粘贴后按 Ctrl+J 发送，输入 exit 或空行结束。",
    )

    history: list[dict[str, str]] = []
    try:
        while True:
            raw_user_input = prompt_input("user> ", "cyan")
            normalized_user_input = raw_user_input.strip()
            if not normalized_user_input:
                break
            if normalized_user_input.lower() in {"exit", "quit"}:
                break

            user_input = raw_user_input.rstrip("\r\n")
            try:
                result = agent.run(user_input, history=history)
            except ValueError as exc:
                print_color_prefix("agent> ", "red", f"启动失败: {exc}")
                continue

            history = result.messages
    finally:
        agent.close()


if __name__ == "__main__":
    main()
