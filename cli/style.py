from __future__ import annotations

import os
import sys
import threading
from contextlib import contextmanager

from colorama import Fore, Style, just_fix_windows_console


just_fix_windows_console()


RESET = Style.RESET_ALL
CYAN = Fore.CYAN
YELLOW = Fore.YELLOW
RED = Fore.RED
GREEN = Fore.GREEN

WINDOWS_COLOR_MAP = {
    "cyan": 0x0B,
    "yellow": 0x0E,
    "red": 0x0C,
    "green": 0x0A,
}
_print_lock = threading.RLock()
_output_pause_event = threading.Event()
_output_pause_event.set()
_output_pause_owner: int | None = None


def color_text(text: str, color: str) -> str:
    return f"{color}{text}{RESET}"


def cyan_text(text: str) -> str:
    return color_text(text, CYAN)


def yellow_text(text: str) -> str:
    return color_text(text, YELLOW)


def red_text(text: str) -> str:
    return color_text(text, RED)


def green_text(text: str) -> str:
    return color_text(text, GREEN)


def pause_cli_output() -> None:
    global _output_pause_owner
    _output_pause_owner = threading.get_ident()
    _output_pause_event.clear()


def resume_cli_output() -> None:
    global _output_pause_owner
    _output_pause_owner = None
    _output_pause_event.set()


def _wait_until_output_allowed() -> None:
    current_thread_id = threading.get_ident()
    if _output_pause_owner == current_thread_id:
        return
    _output_pause_event.wait()


@contextmanager
def _windows_console_color(color_name: str):
    if os.name != "nt":
        yield False
        return

    try:
        import ctypes

        kernel32 = ctypes.windll.kernel32
        handle = kernel32.GetStdHandle(-11)
        csbi = ctypes.create_string_buffer(22)
        if not kernel32.GetConsoleScreenBufferInfo(handle, csbi):
            yield False
            return

        default_attributes = int.from_bytes(csbi.raw[8:10], byteorder="little")
        color_value = WINDOWS_COLOR_MAP.get(color_name)
        if color_value is None:
            yield False
            return

        kernel32.SetConsoleTextAttribute(handle, color_value)
        try:
            yield True
        finally:
            kernel32.SetConsoleTextAttribute(handle, default_attributes)
        return
    except Exception:
        yield False


def print_color_prefix(
    prefix: str,
    color_name: str,
    content: str = "",
    *,
    end: str = "\n",
    flush: bool = False,
) -> None:
    _wait_until_output_allowed()
    with _print_lock:
        with _windows_console_color(color_name) as used_native_color:
            if used_native_color:
                sys.stdout.write(prefix)
                sys.stdout.write(content)
                sys.stdout.write(end)
                if flush:
                    sys.stdout.flush()
                return

        color_func_map = {
            "cyan": cyan_text,
            "yellow": yellow_text,
            "red": red_text,
            "green": green_text,
        }
        color_func = color_func_map.get(color_name, lambda text: text)
        print(f"{color_func(prefix)}{content}", end=end, flush=flush)
