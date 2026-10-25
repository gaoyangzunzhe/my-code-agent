from __future__ import annotations

import os
import sys
from dataclasses import dataclass, field
from pathlib import Path


def default_data_dir() -> Path:
    """平台用户数据目录，用于全局记忆、task 数据库等可写数据。"""

    if sys.platform == "win32":
        base = os.getenv("LOCALAPPDATA")
        if base:
            return Path(base) / "my-code-agent"
        return Path.home() / "AppData" / "Local" / "my-code-agent"
    if sys.platform == "darwin":
        return Path.home() / "Library" / "Application Support" / "my-code-agent"
    base = os.getenv("XDG_DATA_HOME")
    if base:
        return Path(base) / "my-code-agent"
    return Path.home() / ".local" / "share" / "my-code-agent"


@dataclass(frozen=True)
class ModelConfig:
    model: str | None = None
    api_key: str | None = None
    base_url: str | None = None
    temperature: float = 0

    def __repr__(self) -> str:
        key = "***" if self.api_key else None
        return (
            f"ModelConfig(model={self.model!r}, api_key={key}, "
            f"base_url={self.base_url!r}, temperature={self.temperature!r})"
        )


@dataclass(frozen=True)
class AgentConfig:
    workspace_dir: Path
    working_directory: Path | None = None
    model: ModelConfig = field(default_factory=ModelConfig)
    data_dir: Path | None = None
    skill_dirs: tuple[Path, ...] = ()
    max_steps: int = 100

    def resolved_data_dir(self) -> Path:
        return self.data_dir or default_data_dir()
