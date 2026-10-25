from __future__ import annotations

from harness.security.confirmation import ConfirmationRequest


def create_terminal_confirmation_handler():
    """CLI 的 y/n 终端确认处理器；配合 cli.style 的暂停机制使用。"""

    def confirm(request: ConfirmationRequest) -> bool:
        from cli.input import prompt_input
        from cli.style import (
            pause_cli_output,
            print_color_prefix,
            resume_cli_output,
        )

        pause_cli_output()
        try:
            lines = [request.message]
            if request.command:
                lines.append(f"命令: {request.command}")
            if request.path:
                lines.append(f"路径: {request.path}")
            print_color_prefix("", "yellow", "\n".join(lines))

            while True:
                answer = prompt_input("[y/n]> ").strip().lower()
                if answer == "y":
                    return True
                if answer == "n":
                    return False
                print_color_prefix("", "yellow", "请输入 y 或 n。")
        finally:
            resume_cli_output()

    return confirm
