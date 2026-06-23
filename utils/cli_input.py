from __future__ import annotations

import os
import sys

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


def _prompt_with_builtin_input(prompt: str, color_name: str | None = None) -> str:
    if color_name is None:
        return input(prompt)

    print_color_prefix(prompt, color_name, end="", flush=True)
    return input()


def _prompt_with_msvcrt(prompt: str, color_name: str | None = None) -> str:
    import msvcrt

    if color_name is None:
        sys.stdout.write(prompt)
        sys.stdout.flush()
    else:
        print_color_prefix(prompt, color_name, end="", flush=True)

    buffer: list[str] = []
    cursor_position = 0

    def redraw_line() -> None:
        rendered_text = "".join(buffer)
        sys.stdout.write("\r")
        if color_name is None:
            sys.stdout.write(prompt)
        else:
            print_color_prefix(prompt, color_name, end="")
        sys.stdout.write(rendered_text)
        sys.stdout.write(" ")
        sys.stdout.write("\b")

        trailing_chars = len(buffer) - cursor_position
        if trailing_chars > 0:
            sys.stdout.write("\b" * trailing_chars)
        sys.stdout.flush()

    while True:
        char = msvcrt.getwch()

        if char in {"\r", "\n"}:
            sys.stdout.write("\n")
            sys.stdout.flush()
            return "".join(buffer)

        if char == "\x03":
            raise KeyboardInterrupt

        if char == "\x1a":
            raise EOFError

        if char in {"\x00", "\xe0"}:
            special_key = msvcrt.getwch()
            if special_key == "K":
                if cursor_position > 0:
                    cursor_position -= 1
                    redraw_line()
            elif special_key == "M":
                if cursor_position < len(buffer):
                    cursor_position += 1
                    redraw_line()
            continue

        if char == "\x08":
            if cursor_position > 0:
                buffer.pop(cursor_position - 1)
                cursor_position -= 1
                redraw_line()
            continue

        buffer.insert(cursor_position, char)
        cursor_position += 1
        redraw_line()


def prompt_input(prompt: str, color_name: str | None = None) -> str:
    if os.name == "nt":
        return _prompt_with_msvcrt(prompt, color_name)

    return _prompt_with_builtin_input(prompt, color_name)
