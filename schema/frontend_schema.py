from __future__ import annotations

from pydantic import BaseModel, Field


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
