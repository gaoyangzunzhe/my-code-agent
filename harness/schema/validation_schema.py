from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

from harness.schema.tool_response_schema import ToolResponseSchema


class ValidateChangesInputSchema(BaseModel):
    entry_file: str | None = Field(
        default=None,
        description="可选的前端入口文件；不传时会根据已修改文件和当前工作目录自动推断。",
    )


class ValidationCheckSchema(BaseModel):
    name: str
    ok: bool
    files: list[str] = Field(default_factory=list)
    message: str
    status: str
    command: str | None = None


class StructuredValidationCheckSchema(BaseModel):
    name: str
    category: str
    status: str
    files: list[str] = Field(default_factory=list)
    message: str
    headline: str
    command: str | None = None


class ValidateChangesResponseSchema(ToolResponseSchema):
    action: Literal["validate_changes"]
    modified_files: list[str] = Field(default_factory=list)
    checks: list[ValidationCheckSchema] = Field(default_factory=list)
    passed_checks: list[StructuredValidationCheckSchema] = Field(default_factory=list)
    failed_checks: list[StructuredValidationCheckSchema] = Field(default_factory=list)
    skipped_checks: list[StructuredValidationCheckSchema] = Field(default_factory=list)
    primary_failure: StructuredValidationCheckSchema | None = None
    suggested_next_actions: list[str] = Field(default_factory=list)
    summary: str | None = None
