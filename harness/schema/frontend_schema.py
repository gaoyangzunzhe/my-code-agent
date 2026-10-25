from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field

from harness.schema.tool_response_schema import ToolResponseSchema


class ReviewFrontendInputSchema(BaseModel):
    entry_file: str = Field(
        default="index.html",
        description="Frontend entry HTML file to review, relative to the current working directory.",
    )
    preview_port: int = Field(
        default=8000,
        ge=1024,
        le=65535,
        description="Preferred local preview port. The tool may choose a nearby free port.",
    )
    start_preview: bool = Field(
        default=True,
        description="Whether to start or reuse a local preview server for the current working directory.",
    )


class ReviewFrontendResponseSchema(ToolResponseSchema):
    action: Literal["review_frontend"]
    workspace_root: str | None = None
    working_directory: str | None = None
    entry_file: str | None = None
    detected_stack: str | None = None
    stack_evidence: list[str] = Field(default_factory=list)
    stack_notes: list[str] = Field(default_factory=list)
    checked_files: list[str] = Field(default_factory=list)
    issues: list[str] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
    preview: dict[str, Any] | None = None
    summary: str | None = None
