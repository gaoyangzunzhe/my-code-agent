from __future__ import annotations

from pydantic import BaseModel, ConfigDict


class ToolResponseSchema(BaseModel):
    model_config = ConfigDict(extra="forbid")

    action: str
    ok: bool
    error: str | None = None
    message: str | None = None
    retryable: bool | None = None
    suggested_action: str | None = None
    conflict_type: str | None = None
