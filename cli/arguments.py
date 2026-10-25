from __future__ import annotations

import argparse
from pathlib import Path
from typing import Any


def parse_launch_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Run the local agent loop.")
    parser.add_argument(
        "--workspace-dir",
        dest="workspace_dir",
        help="Workspace directory for file and command tools. Defaults to the current terminal directory.",
    )
    parser.add_argument(
        "--working-directory",
        dest="working_directory",
        help="Default working directory inside the workspace for relative paths.",
    )
    return parser.parse_args()


def build_launch_config(args: argparse.Namespace) -> dict[str, str]:
    current_terminal_directory = Path.cwd().resolve()
    workspace_dir = args.workspace_dir or str(current_terminal_directory)

    launch_config: dict[str, str] = {
        "workspace_dir": workspace_dir,
    }

    if args.working_directory:
        launch_config["working_directory"] = args.working_directory

    return launch_config


def apply_launch_config(payload: dict[str, Any], launch_config: dict[str, str]) -> dict[str, Any]:
    if "workspace_dir" not in payload and launch_config.get("workspace_dir"):
        payload["workspace_dir"] = launch_config["workspace_dir"]

    if "working_directory" not in payload and launch_config.get("working_directory"):
        payload["working_directory"] = launch_config["working_directory"]

    return payload
