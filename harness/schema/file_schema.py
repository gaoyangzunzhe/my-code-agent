from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

from harness.schema.tool_response_schema import ToolResponseSchema


class ReadFileInputSchema(BaseModel):
    file_path: str = Field(..., description="要读取的文件路径，支持相对工作区路径。")
    max_chars: int = Field(
        default=20_000,
        ge=1,
        le=200_000,
        description="最多返回多少字符。",
    )


class EditFileInputSchema(BaseModel):
    file_path: str = Field(..., description="要编辑的文件路径。")
    old_text: str = Field(..., description="将被替换的原文本。")
    new_text: str = Field(..., description="替换后的新文本。")
    replace_all: bool = Field(default=False, description="是否替换全部匹配内容。")
    expected_hash: str | None = Field(
        default=None,
        description="可选的文件内容哈希；如果当前文件哈希不匹配则拒绝写入。",
    )
    validate_python: bool = Field(
        default=False,
        description="如果为 true 且目标文件是 Python 文件，则写入前做语法校验。",
    )


class WriteFileInputSchema(BaseModel):
    file_path: str = Field(..., description="要写入的文件路径。")
    content: str = Field(..., description="完整文件内容。")
    overwrite: bool = Field(default=True, description="如果文件已存在，是否允许覆盖。")
    expected_hash: str | None = Field(
        default=None,
        description="可选的文件内容哈希；如果当前文件哈希不匹配则拒绝写入。",
    )
    validate_python: bool = Field(
        default=False,
        description="如果为 true 且目标文件是 Python 文件，则写入前做语法校验。",
    )


class SearchPathsInputSchema(BaseModel):
    query: str = Field(default="", description="按文件名或相对路径模糊搜索的关键词。")
    glob_pattern: str = Field(
        default="**/*",
        description="文件匹配模式，例如 **/*.py。",
    )
    include_files: bool = Field(default=True, description="是否在结果中包含文件。")
    include_directories: bool = Field(default=True, description="是否在结果中包含目录。")
    limit: int = Field(default=50, ge=1, le=200, description="最多返回多少条结果。")


class SearchTextInputSchema(BaseModel):
    query: str = Field(..., min_length=1, description="要搜索的文本内容。")
    glob_pattern: str = Field(
        default="**/*",
        description="文件匹配模式，例如 **/*.py 或 **/*.{md,txt}。",
    )
    case_sensitive: bool = Field(default=False, description="是否区分大小写。")
    context_lines: int = Field(default=0, ge=0, le=5, description="每个命中前后返回多少行上下文。")
    limit: int = Field(default=50, ge=1, le=200, description="最多返回多少条命中结果。")


class FileEditOperationSchema(BaseModel):
    type: Literal["replace_block", "insert_before", "insert_after", "delete_block"] = Field(
        ...,
        description="编辑操作类型。",
    )
    old_text: str | None = Field(
        default=None,
        description="replace_block 或 delete_block 使用的目标文本。",
    )
    new_text: str | None = Field(
        default=None,
        description="replace_block 使用的新文本。",
    )
    anchor: str | None = Field(
        default=None,
        description="insert_before 或 insert_after 使用的锚点文本。",
    )
    text: str | None = Field(
        default=None,
        description="insert_before 或 insert_after 要插入的文本。",
    )
    replace_all: bool = Field(
        default=False,
        description="replace_block 时是否替换全部匹配。",
    )


class ApplyFileEditsInputSchema(BaseModel):
    file_path: str = Field(..., description="要编辑的文件路径。")
    operations: list[FileEditOperationSchema] = Field(
        ...,
        min_length=1,
        description="按顺序执行的结构化编辑操作列表。",
    )
    expected_hash: str | None = Field(
        default=None,
        description="可选的文件内容哈希；如果当前文件哈希不匹配则拒绝写入。",
    )
    create_if_missing: bool = Field(
        default=False,
        description="目标文件不存在时是否允许创建。",
    )
    validate_python: bool = Field(
        default=False,
        description="如果为 true 且目标文件是 Python 文件，则写入前做语法校验。",
    )


class ReadFileResponseSchema(ToolResponseSchema):
    action: Literal["read_file"]
    path: str | None = None
    content: str | None = None
    content_hash: str | None = None
    content_length: int | None = None
    truncated: bool | None = None


class FileMutationResponseSchema(ToolResponseSchema):
    action: Literal["edit_file", "write_file", "apply_file_edits"]
    path: str | None = None
    expected_hash: str | None = None
    current_hash: str | None = None
    previous_hash: str | None = None
    bytes_written: int | None = None
    replace_count: int | None = None
    operation_count: int | None = None
    operation_index: int | None = None
    auto_retried_after_conflict: bool | None = None


class SearchPathsResponseSchema(ToolResponseSchema):
    action: Literal["search_paths"]
    count: int = 0
    paths: list[str] = Field(default_factory=list)
    entries: list[dict[str, str]] = Field(default_factory=list)


class SearchTextMatchSchema(BaseModel):
    path: str
    line_number: int
    line: str
    before_context: list[str] = Field(default_factory=list)
    after_context: list[str] = Field(default_factory=list)


class SearchTextResponseSchema(ToolResponseSchema):
    action: Literal["search_text"]
    count: int = 0
    truncated: bool = False
    matches: list[SearchTextMatchSchema] = Field(default_factory=list)
