from __future__ import annotations

import os

from utils.cli_style import print_color_prefix


def _configure_readline() -> None:
    try:
        import readline  # type: ignore

        readline.parse_and_bind("set bind-tty-special-chars off")
        readline.parse_and_bind("set input-meta on")
        readline.parse_and_bind("set output-meta on")
        readline.parse_and_bind("set convert-meta off")
    except ImportError:
        return


_configure_readline()


def _build_prompt_message(prompt: str, color_name: str | None = None) -> list[tuple[str, str]]:
    if color_name is None:
        return [("", prompt)]
    return [(f"class:{color_name}", prompt)]


def _prompt_with_builtin_input(prompt: str, color_name: str | None = None) -> str:
    if color_name is None:
        return input(prompt)

    print_color_prefix(prompt, color_name, end="", flush=True)
    return input()


def _prompt_with_prompt_toolkit(prompt: str, color_name: str | None = None) -> str:
    try:
        from prompt_toolkit import prompt as pt_prompt
        from prompt_toolkit.formatted_text import FormattedText
        from prompt_toolkit.key_binding import KeyBindings
        from prompt_toolkit.styles import Style
    except ImportError:
        return _prompt_with_builtin_input(prompt, color_name)

    style = Style.from_dict(
        {
            "cyan": "ansicyan",
            "yellow": "ansiyellow",
            "red": "ansired",
            "green": "ansigreen",
        }
    )

    bindings = KeyBindings()

    @bindings.add("enter")
    def _submit(event) -> None:
        buffer = event.app.current_buffer
        if "\n" in buffer.text:
            buffer.insert_text("\n")
            return

        event.app.exit(result=buffer.text)

    @bindings.add("c-j")
    def _submit_multiline(event) -> None:
        event.app.exit(result=event.app.current_buffer.text)

    @bindings.add("escape", "enter")
    def _submit_with_escape(event) -> None:
        event.app.exit(result=event.app.current_buffer.text)

    return pt_prompt(
        FormattedText(_build_prompt_message(prompt, color_name)),
        key_bindings=bindings,
        multiline=True,
        wrap_lines=True,
        prompt_continuation=lambda width, line_number, is_soft_wrap: "... ",
        style=style,
    )


def prompt_input(prompt: str, color_name: str | None = None) -> str:
    if os.name == "nt":
        return _prompt_with_prompt_toolkit(prompt, color_name)

    return _prompt_with_builtin_input(prompt, color_name)
