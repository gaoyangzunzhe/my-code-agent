from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass(frozen=True)
class RunError:
    code: str
    message: str
    retryable: bool = False


@dataclass
class RunResult:
    ok: bool
    reply: str
    steps: int
    messages: list[dict[str, Any]]
    error: RunError | None = None
    warnings: list[str] = field(default_factory=list)
