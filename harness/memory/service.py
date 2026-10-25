from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

from harness.protocol.messages import HumanMessage, SystemMessage

from harness.schema.memory_schema import (
    MemoryConsolidationBatchSchema,
    MemoryExtractionBatchSchema,
    MemoryLookupScope,
    MemoryLookupType,
    MemoryRecordSchema,
    MemoryScope,
    MemoryWriteSchema,
)
from harness.security import get_workspace_root
from harness.models.client import load_llm
from harness.protocol.events import emit_event
from harness.runtime.context import get_runtime_context

MEMORY_DIR_NAME = ".memory"
GLOBAL_INDEX_FILE_NAME = "global_index.md"
PROJECT_INDEX_FILE_NAME = "project_index.md"
GLOBAL_FILE_PREFIX = "global"
PROJECT_FILE_PREFIX = "project"
MEMORY_FILE_LIMIT = 10
RECENT_DIALOGUE_ROUND_LIMIT = 10
RECENT_TEXT_MESSAGE_LIMIT = RECENT_DIALOGUE_ROUND_LIMIT * 2
MEMORY_TYPES = {"user", "rule", "project", "reference"}


def _load_builtin_prompt(resource_name: str) -> str:
    from importlib.resources import files

    return (
        files("harness.resources.prompts").joinpath(resource_name).read_text(encoding="utf-8").strip()
    )


def _get_global_memory_dir() -> Path:
    """全局记忆写入可写数据目录；未配置时回退到包根目录（源码态兼容）。"""

    context = get_runtime_context()
    if context.data_dir is not None:
        return context.data_dir / "memory"
    return Path(__file__).resolve().parent.parent.parent / MEMORY_DIR_NAME


def _get_memory_dir(scope: MemoryScope) -> Path:
    if scope == "global":
        return _get_global_memory_dir()
    return get_workspace_root() / MEMORY_DIR_NAME


def _get_index_path(scope: MemoryScope) -> Path:
    memory_dir = _get_memory_dir(scope)
    return memory_dir / (
        GLOBAL_INDEX_FILE_NAME if scope == "global" else PROJECT_INDEX_FILE_NAME
    )


def ensure_memory_directories() -> None:
    for scope in ("global", "project"):
        memory_dir = _get_memory_dir(scope)
        memory_dir.mkdir(parents=True, exist_ok=True)
        index_path = _get_index_path(scope)
        if not index_path.exists():
            index_path.write_text("", encoding="utf-8")
        rebuild_memory_index(scope)


def _load_prompt_text(prompt_path: Path) -> str:
    return prompt_path.read_text(encoding="utf-8").strip()


def _extract_response_text(content: Any) -> str:
    if isinstance(content, str):
        return content.strip()

    if isinstance(content, list):
        parts: list[str] = []
        for item in content:
            if isinstance(item, dict) and item.get("type") == "text":
                parts.append(str(item.get("text", "")))
        return "\n".join(part for part in parts if part).strip()

    return str(content).strip()


def _strip_json_fence(text: str) -> str:
    stripped = text.strip()
    if stripped.startswith("```json"):
        stripped = stripped[7:]
    elif stripped.startswith("```"):
        stripped = stripped[3:]

    if stripped.endswith("```"):
        stripped = stripped[:-3]

    return stripped.strip()


def _invoke_json_schema(
    prompt_text: str,
    human_content: str,
    schema_class: type[MemoryExtractionBatchSchema] | type[MemoryConsolidationBatchSchema],
    schema_hint: str,
) -> MemoryExtractionBatchSchema | MemoryConsolidationBatchSchema:
    llm = get_runtime_context().model_client or load_llm()
    response = llm.invoke(
        [
            SystemMessage(
                content=(
                    f"{prompt_text}\n\n"
                    "你必须只返回一个合法 JSON 对象，不要返回解释、标题、markdown 或代码块。\n"
                    f"JSON 格式要求：{schema_hint}"
                )
            ),
            HumanMessage(content=human_content),
        ]
    )
    response_text = _strip_json_fence(_extract_response_text(response.content))
    payload = json.loads(response_text)
    return schema_class.model_validate(payload)


def _slugify_name(name: str) -> str:
    normalized = re.sub(r"[^a-zA-Z0-9\u4e00-\u9fff]+", "_", name.strip().lower())
    normalized = normalized.strip("_")
    return normalized or "memory"


def _memory_file_name(name: str, scope: MemoryScope) -> str:
    prefix = GLOBAL_FILE_PREFIX if scope == "global" else PROJECT_FILE_PREFIX
    return f"{prefix}_{_slugify_name(name)}.md"


def _get_memory_file_prefix(scope: MemoryScope) -> str:
    return f"{GLOBAL_FILE_PREFIX}_" if scope == "global" else f"{PROJECT_FILE_PREFIX}_"


def _serialize_memory_file(record: MemoryRecordSchema) -> str:
    normalized_name = record.name.replace("\r", " ").replace("\n", " ").strip()
    normalized_description = (
        record.description.replace("\r", " ").replace("\n", " ").strip()
    )
    body = record.body.rstrip()
    indented_body = "\n".join(
        f"  {line}" if line else "  " for line in body.splitlines()
    )
    if not indented_body:
        indented_body = "  "

    return (
        "---\n"
        f"name: {normalized_name}\n"
        f"type: {record.type}\n"
        f"description: {normalized_description}\n"
        "body: |\n"
        f"{indented_body}\n"
        "---\n"
    )


def _parse_memory_file(memory_path: Path) -> dict[str, str] | None:
    raw_text = memory_path.read_text(encoding="utf-8").strip()
    if not raw_text.startswith("---\n") or not raw_text.endswith("\n---"):
        return None

    content = raw_text[4:-4].strip("\n")
    lines = content.splitlines()
    metadata: dict[str, str] = {}
    body_lines: list[str] = []
    in_body = False

    for line in lines:
        if in_body:
            body_lines.append(line[2:] if line.startswith("  ") else line)
            continue

        if line == "body: |":
            in_body = True
            continue

        if ":" not in line:
            continue

        key, value = line.split(":", 1)
        metadata[key.strip()] = value.strip()

    memory_type = metadata.get("type", "")
    if not metadata.get("name") or memory_type not in MEMORY_TYPES:
        return None

    return {
        "name": metadata["name"],
        "type": memory_type,
        "description": metadata.get("description", ""),
        "body": "\n".join(body_lines).rstrip(),
        "path": str(memory_path),
    }


def _iter_memory_files(scope: MemoryScope) -> list[Path]:
    memory_dir = _get_memory_dir(scope)
    index_path = _get_index_path(scope)
    file_prefix = _get_memory_file_prefix(scope)
    files: list[Path] = []
    for path in sorted(memory_dir.glob("*.md")):
        if path == index_path:
            continue
        if not path.name.startswith(file_prefix):
            continue
        files.append(path)
    return files


def list_memory_entries(scope: MemoryScope) -> list[dict[str, str]]:
    entries: list[dict[str, str]] = []
    for memory_path in _iter_memory_files(scope):
        parsed = _parse_memory_file(memory_path)
        if parsed is None:
            continue
        entries.append(parsed)
    return entries


def rebuild_memory_index(scope: MemoryScope) -> None:
    lines = [
        f"{entry['type']} | {entry['name']} | {entry['description']}"
        for entry in list_memory_entries(scope)
    ]
    _get_index_path(scope).write_text("\n".join(lines), encoding="utf-8")


def _write_memory_record(scope: MemoryScope, record: MemoryRecordSchema) -> Path:
    ensure_memory_directories()
    target_path = _get_memory_dir(scope) / _memory_file_name(record.name, scope)
    target_path.write_text(_serialize_memory_file(record), encoding="utf-8")
    rebuild_memory_index(scope)
    return target_path


def _memory_similarity_score(existing: dict[str, str], record: MemoryRecordSchema) -> int:
    score = 0
    if existing.get("name", "").strip().lower() == record.name.strip().lower():
        score += 4
    if existing.get("type") == record.type:
        score += 3
    if existing.get("description", "").strip() == record.description.strip():
        score += 2
    if existing.get("body", "").strip() == record.body.strip():
        score += 10
    return score


def _merge_description(existing: str, incoming: str) -> str:
    existing_text = existing.strip()
    incoming_text = incoming.strip()

    if not existing_text:
        return incoming_text
    if not incoming_text or existing_text == incoming_text:
        return existing_text
    if existing_text in incoming_text:
        return incoming_text
    if incoming_text in existing_text:
        return existing_text

    merged_text = f"{existing_text}；{incoming_text}"
    return merged_text if len(merged_text) <= 200 else (incoming_text if len(incoming_text) > len(existing_text) else existing_text)


def _merge_body(existing: str, incoming: str) -> str:
    existing_text = existing.strip()
    incoming_text = incoming.strip()

    if not existing_text:
        return incoming_text
    if not incoming_text or existing_text == incoming_text:
        return existing_text
    if existing_text in incoming_text:
        return incoming_text
    if incoming_text in existing_text:
        return existing_text

    merged_lines: list[str] = []
    seen: set[str] = set()
    for chunk in (existing_text, incoming_text):
        for line in chunk.splitlines():
            normalized = line.strip()
            if not normalized or normalized in seen:
                continue
            seen.add(normalized)
            merged_lines.append(line.rstrip())

    if merged_lines:
        return "\n".join(merged_lines)
    return incoming_text or existing_text


def upsert_memory_record(scope: MemoryScope, record: MemoryRecordSchema) -> dict[str, Any]:
    ensure_memory_directories()
    current_entries = list_memory_entries(scope)
    best_match: dict[str, str] | None = None
    best_score = 0

    for entry in current_entries:
        score = _memory_similarity_score(entry, record)
        if score > best_score:
            best_score = score
            best_match = entry

    if best_match is None or best_score < 6:
        target_path = _write_memory_record(scope, record)
        return {
            "ok": True,
            "action": "created",
            "scope": scope,
            "name": record.name,
            "type": record.type,
            "path": str(target_path),
            "message": f"已创建{scope}记忆: {record.name}",
        }

    merged_record = MemoryRecordSchema(
        name=best_match["name"],
        type=record.type,
        description=_merge_description(best_match["description"], record.description),
        body=_merge_body(best_match["body"], record.body),
    )
    target_path = _write_memory_record(scope, merged_record)
    return {
        "ok": True,
        "action": "updated",
        "scope": scope,
        "name": merged_record.name,
        "type": merged_record.type,
        "path": str(target_path),
        "matched_name": best_match["name"],
        "message": f"已更新{scope}记忆: {merged_record.name}",
    }


def _delete_all_memory_files(scope: MemoryScope) -> None:
    for memory_path in _iter_memory_files(scope):
        memory_path.unlink(missing_ok=True)
    rebuild_memory_index(scope)


def load_memory_entry(memory_name: str, scope: str = "auto") -> dict[str, Any]:
    normalized_name = memory_name.strip().lower()
    for current_scope in _get_scope_order(scope):
        for entry in list_memory_entries(current_scope):
            if entry["name"].strip().lower() == normalized_name:
                return {
                    "ok": True,
                    "scope": current_scope,
                    "memory": entry,
                }

    return {
        "ok": False,
        "error": "memory_not_found",
        "memory_name": memory_name,
        "scope": scope,
    }


def _get_scope_order(scope: MemoryLookupScope | str) -> list[MemoryScope]:
    if scope == "global":
        return ["global"]
    if scope == "project":
        return ["project"]
    return ["project", "global"]


def _matches_memory_type(entry: dict[str, str], memory_type: MemoryLookupType) -> bool:
    if memory_type == "all":
        return True
    return entry.get("type") == memory_type


def query_memory_entries(
    memory_name: str | None = None,
    scope: MemoryLookupScope = "auto",
    memory_type: MemoryLookupType = "all",
) -> dict[str, Any]:
    normalized_name = (memory_name or "").strip()

    if normalized_name:
        result = load_memory_entry(normalized_name, scope)
        if not result.get("ok"):
            return result

        memory = result.get("memory", {})
        if not isinstance(memory, dict) or not _matches_memory_type(memory, memory_type):
            return {
                "ok": False,
                "error": "memory_not_found",
                "memory_name": normalized_name,
                "scope": scope,
                "memory_type": memory_type,
            }

        return {
            "ok": True,
            "mode": "load",
            "scope": result["scope"],
            "memory": memory,
        }

    summaries: list[dict[str, str]] = []
    for current_scope in _get_scope_order(scope):
        for entry in list_memory_entries(current_scope):
            if not _matches_memory_type(entry, memory_type):
                continue
            summaries.append(
                {
                    "scope": current_scope,
                    "name": entry["name"],
                    "type": entry["type"],
                    "description": entry["description"],
                }
            )

    return {
        "ok": True,
        "mode": "list",
        "scope": scope,
        "memory_type": memory_type,
        "count": len(summaries),
        "memories": summaries,
    }


def build_memory_prompt_section() -> str:
    ensure_memory_directories()
    global_index = _get_index_path("global").read_text(encoding="utf-8").strip()
    project_index = _get_index_path("project").read_text(encoding="utf-8").strip()

    lines = [
        "记忆索引:",
        "- 全局记忆来自 agent 项目根目录的 `.memory`。",
        "- 项目记忆来自当前工作区根目录的 `.memory`。",
        "- 全局记忆和项目记忆都可以由系统自动维护；不要自行声称“无权限写入全局记忆”，除非工具结果明确返回权限错误。",
        "- `load_memory_tool` 支持两种方式：按名称加载完整记忆；或不传名称、只按 scope/type 列出记忆摘要。",
        "- 如果用户明确要求‘记住’、‘写入全局记忆’、‘写入项目记忆’，优先调用 `write_memory_tool` 显式写入，而不是只口头答应。",
        "- 如果用户问的是身份、偏好、语言习惯这类 `user` 信息，默认先查项目记忆里的 `user`，再查全局记忆里的 `user`。",
        "- 读取优先级：用户身份、语言习惯、长期协作偏好，优先参考全局记忆。",
        "- 读取优先级：当前项目事实、项目约束、reference，优先参考项目记忆。",
        "- `rule` 可能出现在全局或项目记忆里；跨项目规则优先看全局，项目内规则优先看项目。",
        "",
        "全局记忆索引:",
        global_index or "(空)",
        "",
        "项目记忆索引:",
        project_index or "(空)",
    ]
    return "\n".join(lines)


def _collect_recent_text_messages(messages: list[dict[str, Any]]) -> list[dict[str, str]]:
    text_messages: list[dict[str, str]] = []
    for message in messages:
        role = str(message.get("role", "")).strip()
        if role not in {"user", "assistant"}:
            continue

        content = message.get("content", "")
        if not isinstance(content, str):
            continue

        stripped = content.strip()
        if not stripped:
            continue

        text_messages.append(
            {
                "role": role,
                "content": stripped,
            }
        )

    return text_messages[-RECENT_TEXT_MESSAGE_LIMIT:]


def _format_messages_for_memory(messages: list[dict[str, str]]) -> str:
    sections: list[str] = []
    for index, message in enumerate(messages, start=1):
        sections.append(f"[{index}] {message['role']}\n{message['content']}")
    return "\n\n".join(sections)


def _invoke_memory_extraction(
    messages: list[dict[str, Any]],
) -> MemoryExtractionBatchSchema | None:
    recent_messages = _collect_recent_text_messages(messages)
    if not recent_messages:
        return None

    index_text = build_memory_prompt_section()
    return _invoke_json_schema(
        _load_builtin_prompt("memory_extract.txt"),
        (
            f"现有记忆索引如下：\n{index_text}\n\n"
            f"最近文本消息如下：\n{_format_messages_for_memory(recent_messages)}"
        ),
        MemoryExtractionBatchSchema,
        (
            '{"memories":[{"name":"记忆名称","type":"user|rule|project|reference",'
            '"description":"一句话概述","body":"完整内容","scope":"global|project"}]}'
        ),
    )


def _invoke_memory_consolidation(
    scope: MemoryScope,
) -> MemoryConsolidationBatchSchema | None:
    entries = list_memory_entries(scope)
    if len(entries) <= MEMORY_FILE_LIMIT:
        return None

    parts: list[str] = []
    for entry in entries:
        parts.append(
            "\n".join(
                [
                    f"name: {entry['name']}",
                    f"type: {entry['type']}",
                    f"description: {entry['description']}",
                    "body:",
                    entry["body"],
                ]
            )
        )

    return _invoke_json_schema(
        _load_builtin_prompt("memory_consolidate.txt"),
        (
            f"记忆范围: {scope}\n\n"
            "当前所有记忆如下：\n\n"
            + "\n\n---\n\n".join(parts)
        ),
        MemoryConsolidationBatchSchema,
        (
            '{"memories":[{"name":"记忆名称","type":"user|rule|project|reference",'
            '"description":"一句话概述","body":"完整内容"}]}'
        ),
    )


def _store_extracted_memories(batch: MemoryExtractionBatchSchema) -> bool:
    wrote_any = False
    for memory in batch.memories:
        record = MemoryRecordSchema(
            name=memory.name,
            type=memory.type,
            description=memory.description,
            body=memory.body,
        )
        upsert_memory_record(memory.scope, record)
        wrote_any = True
    return wrote_any


def _consolidate_scope_memories(scope: MemoryScope) -> bool:
    batch = _invoke_memory_consolidation(scope)
    if batch is None or not batch.memories:
        return False

    _delete_all_memory_files(scope)
    for record in batch.memories:
        upsert_memory_record(scope, record)
    return True


def write_memory(
    name: str,
    memory_type: str,
    description: str,
    body: str,
    scope: MemoryScope,
) -> dict[str, Any]:
    record = MemoryRecordSchema(
        name=name,
        type=memory_type,  # type: ignore[arg-type]
        description=description,
        body=body,
    )
    return upsert_memory_record(scope, record)


def run_memory_pipeline(messages: list[dict[str, Any]]) -> None:
    try:
        ensure_memory_directories()
        extracted_batch = _invoke_memory_extraction(messages)
        wrote_any = extracted_batch is not None and _store_extracted_memories(
            extracted_batch
        )

        compacted_any = False
        for scope in ("global", "project"):
            compacted_any = _consolidate_scope_memories(scope) or compacted_any

        if wrote_any or compacted_any:
            emit_event("memory_updated", payload={"status": "updated"})
    except Exception as exc:  # pragma: no cover
        emit_event(
            "warning",
            payload={"code": "memory_pipeline_skipped", "message": f"记忆提取已跳过: {exc}"},
        )
