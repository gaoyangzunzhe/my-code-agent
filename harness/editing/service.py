from __future__ import annotations

import hashlib
import os
import shutil
import tempfile
import threading
from datetime import datetime
from pathlib import Path
from typing import Any

from harness.schema.file_schema import FileEditOperationSchema
from harness.security import format_display_path


_file_locks: dict[str, threading.Lock] = {}
_file_locks_guard = threading.Lock()
FILE_LOCK_CACHE_MAX_SIZE = 4096


def _get_file_lock(file_path: Path) -> threading.Lock:
    lock_key = str(file_path.resolve(strict=False))
    with _file_locks_guard:
        lock = _file_locks.get(lock_key)
        if lock is None:
            lock = threading.Lock()
            _file_locks[lock_key] = lock
            # 防止长会话里编辑过的文件无限累积锁对象导致内存泄漏。
            # 超过上限时丢弃最旧的锁；正在写文件的线程还持有 lock 对象本身，
            # 即使从字典里移除也不影响其正确性（并发安全由锁对象保证）。
            if len(_file_locks) > FILE_LOCK_CACHE_MAX_SIZE:
                try:
                    _file_locks.pop(next(iter(_file_locks)))
                except StopIteration:
                    pass
        return lock


def _calculate_content_hash(content: str) -> str:
    return hashlib.sha256(content.encode("utf-8")).hexdigest()


def _build_backup_path(file_path: Path) -> Path:
    timestamp = datetime.now().strftime("%Y%m%d%H%M%S%f")
    return file_path.with_name(f"{file_path.name}.bak.{timestamp}")


def _validate_python_content(file_path: Path, content: str) -> tuple[bool, str | None]:
    if file_path.suffix.lower() != ".py":
        return True, None

    try:
        compile(content, str(file_path), "exec")
    except SyntaxError as exc:
        return False, f"python_syntax_error: {exc}"

    return True, None


def _atomic_write_text(file_path: Path, content: str) -> tuple[bool, str | None]:
    file_path.parent.mkdir(parents=True, exist_ok=True)

    temp_fd, temp_name = tempfile.mkstemp(
        dir=str(file_path.parent),
        prefix=f".{file_path.name}.",
        suffix=".tmp",
        text=True,
    )
    temp_path = Path(temp_name)
    backup_path: Path | None = None
    file_existed = file_path.exists()

    try:
        with os.fdopen(temp_fd, "w", encoding="utf-8", newline="") as temp_file:
            temp_file.write(content)
            temp_file.flush()
            os.fsync(temp_file.fileno())

        if file_existed:
            backup_path = _build_backup_path(file_path)
            shutil.copy2(file_path, backup_path)

        os.replace(temp_path, file_path)
    except Exception as exc:  # pragma: no cover
        try:
            if temp_path.exists():
                temp_path.unlink()
        except OSError:
            pass

        if backup_path is not None and backup_path.exists() and not file_path.exists():
            try:
                os.replace(backup_path, file_path)
            except OSError:
                pass

        return False, str(exc)

    if backup_path is not None and backup_path.exists():
        try:
            backup_path.unlink()
        except OSError:
            pass

    return True, None


def _build_snapshot(file_path: Path, content: str, *, truncated: bool) -> dict[str, Any]:
    return {
        "path": format_display_path(file_path),
        "content": content,
        "content_hash": _calculate_content_hash(content),
        "content_length": len(content),
        "truncated": truncated,
    }


def read_file_snapshot(file_path: Path, max_chars: int) -> dict[str, Any]:
    content = file_path.read_text(encoding="utf-8")
    truncated = len(content) > max_chars
    displayed_content = content if not truncated else f"{content[:max_chars]}\n...[content truncated]..."
    snapshot = _build_snapshot(file_path, content, truncated=truncated)
    snapshot["content"] = displayed_content
    return snapshot


def _check_expected_hash(
    file_path: Path,
    expected_hash: str | None,
    current_content: str | None,
) -> tuple[bool, dict[str, Any] | None]:
    if expected_hash is None:
        return True, None

    current_hash = None if current_content is None else _calculate_content_hash(current_content)
    if current_hash == expected_hash:
        return True, None

    return False, {
        "ok": False,
        "error": "edit_conflict",
        "path": format_display_path(file_path),
        "expected_hash": expected_hash,
        "current_hash": current_hash,
    }


def _build_write_result(
    file_path: Path,
    *,
    previous_content: str | None,
    updated_content: str,
    extra: dict[str, Any] | None = None,
) -> dict[str, Any]:
    result = {
        "ok": True,
        "path": format_display_path(file_path),
        "previous_hash": None if previous_content is None else _calculate_content_hash(previous_content),
        "current_hash": _calculate_content_hash(updated_content),
        "bytes_written": len(updated_content.encode("utf-8")),
    }
    if extra:
        result.update(extra)
    return result


def _build_retry_failed_result(
    file_path: Path,
    *,
    current_content: str,
    reason: str,
) -> dict[str, Any]:
    return {
        "ok": False,
        "error": "edit_conflict_retry_failed",
        "path": format_display_path(file_path),
        "current_hash": _calculate_content_hash(current_content),
        "reason": reason,
    }


def write_text_file(
    file_path: Path,
    content: str,
    *,
    overwrite: bool,
    expected_hash: str | None = None,
    validate_python: bool = False,
) -> dict[str, Any]:
    file_lock = _get_file_lock(file_path)
    with file_lock:
        previous_content: str | None = None
        if file_path.exists():
            if not file_path.is_file():
                return {"ok": False, "error": "not_a_file"}
            previous_content = file_path.read_text(encoding="utf-8")
            if not overwrite:
                return {"ok": False, "error": "file_already_exists"}
        else:
            if expected_hash is not None:
                return {
                    "ok": False,
                    "error": "edit_conflict",
                    "path": format_display_path(file_path),
                    "expected_hash": expected_hash,
                    "current_hash": None,
                }

        is_valid_hash, conflict = _check_expected_hash(file_path, expected_hash, previous_content)
        if not is_valid_hash:
            return conflict or {"ok": False, "error": "edit_conflict"}

        if validate_python:
            is_valid_python, validation_error = _validate_python_content(file_path, content)
            if not is_valid_python:
                return {"ok": False, "error": validation_error}

        ok, write_error = _atomic_write_text(file_path, content)
        if not ok:
            return {"ok": False, "error": "write_failed", "message": write_error}

        return _build_write_result(
            file_path,
            previous_content=previous_content,
            updated_content=content,
        )


def replace_text_in_file(
    file_path: Path,
    *,
    old_text: str,
    new_text: str,
    replace_all: bool,
    expected_hash: str | None = None,
    validate_python: bool = False,
    auto_retry_on_conflict: bool = False,
) -> dict[str, Any]:
    file_lock = _get_file_lock(file_path)
    with file_lock:
        if not file_path.exists():
            return {"ok": False, "error": "file_not_found"}
        if not file_path.is_file():
            return {"ok": False, "error": "not_a_file"}

        original_content = file_path.read_text(encoding="utf-8")
        retried_after_conflict = False
        is_valid_hash, conflict = _check_expected_hash(file_path, expected_hash, original_content)
        if not is_valid_hash:
            if not auto_retry_on_conflict:
                return conflict or {"ok": False, "error": "edit_conflict"}
            retried_after_conflict = True

        if old_text not in original_content:
            if retried_after_conflict:
                return _build_retry_failed_result(
                    file_path,
                    current_content=original_content,
                    reason="old_text_not_found_after_retry",
                )
            return {"ok": False, "error": "old_text_not_found"}

        if replace_all:
            updated_content = original_content.replace(old_text, new_text)
            replace_count = original_content.count(old_text)
        else:
            updated_content = original_content.replace(old_text, new_text, 1)
            replace_count = 1

        if validate_python:
            is_valid_python, validation_error = _validate_python_content(file_path, updated_content)
            if not is_valid_python:
                return {"ok": False, "error": validation_error}

        ok, write_error = _atomic_write_text(file_path, updated_content)
        if not ok:
            return {"ok": False, "error": "write_failed", "message": write_error}

        return _build_write_result(
            file_path,
            previous_content=original_content,
            updated_content=updated_content,
            extra={
                "replace_count": replace_count,
                "auto_retried_after_conflict": retried_after_conflict,
            },
        )


def _apply_single_operation(
    content: str,
    operation: FileEditOperationSchema,
) -> tuple[bool, str | None, str | None]:
    if operation.type == "replace_block":
        if not operation.old_text:
            return False, None, "replace_block_requires_old_text"
        if operation.old_text not in content:
            return False, None, "replace_block_target_not_found"

        if operation.replace_all:
            return (
                True,
                content.replace(operation.old_text, operation.new_text or ""),
                None,
            )

        return (
            True,
            content.replace(operation.old_text, operation.new_text or "", 1),
            None,
        )

    if operation.type == "insert_before":
        if not operation.anchor:
            return False, None, "insert_before_requires_anchor"
        if operation.anchor not in content:
            return False, None, "insert_before_anchor_not_found"
        return True, content.replace(operation.anchor, f"{operation.text or ''}{operation.anchor}", 1), None

    if operation.type == "insert_after":
        if not operation.anchor:
            return False, None, "insert_after_requires_anchor"
        if operation.anchor not in content:
            return False, None, "insert_after_anchor_not_found"
        return True, content.replace(operation.anchor, f"{operation.anchor}{operation.text or ''}", 1), None

    if operation.type == "delete_block":
        if not operation.old_text:
            return False, None, "delete_block_requires_old_text"
        if operation.old_text not in content:
            return False, None, "delete_block_target_not_found"
        return True, content.replace(operation.old_text, "", 1), None

    return False, None, "unsupported_operation"


def apply_file_edits(
    file_path: Path,
    operations: list[FileEditOperationSchema],
    *,
    expected_hash: str | None = None,
    create_if_missing: bool = False,
    validate_python: bool = False,
    auto_retry_on_conflict: bool = False,
) -> dict[str, Any]:
    file_lock = _get_file_lock(file_path)
    with file_lock:
        if file_path.exists():
            if not file_path.is_file():
                return {"ok": False, "error": "not_a_file"}
            original_content = file_path.read_text(encoding="utf-8")
        else:
            if not create_if_missing:
                return {"ok": False, "error": "file_not_found"}
            original_content = ""

        retried_after_conflict = False
        is_valid_hash, conflict = _check_expected_hash(file_path, expected_hash, original_content)
        if not is_valid_hash:
            if not auto_retry_on_conflict:
                return conflict or {"ok": False, "error": "edit_conflict"}
            retried_after_conflict = True

        updated_content = original_content
        for index, operation in enumerate(operations, start=1):
            is_ok, next_content, error_code = _apply_single_operation(updated_content, operation)
            if not is_ok or next_content is None:
                if retried_after_conflict:
                    return _build_retry_failed_result(
                        file_path,
                        current_content=original_content,
                        reason=f"{error_code}_after_retry",
                    )
                return {
                    "ok": False,
                    "error": error_code,
                    "operation_index": index,
                    "path": format_display_path(file_path),
                }
            updated_content = next_content

        if validate_python:
            is_valid_python, validation_error = _validate_python_content(file_path, updated_content)
            if not is_valid_python:
                return {"ok": False, "error": validation_error}

        ok, write_error = _atomic_write_text(file_path, updated_content)
        if not ok:
            return {"ok": False, "error": "write_failed", "message": write_error}

        return _build_write_result(
            file_path,
            previous_content=original_content,
            updated_content=updated_content,
            extra={
                "operation_count": len(operations),
                "auto_retried_after_conflict": retried_after_conflict,
            },
        )
