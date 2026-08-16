from __future__ import annotations

import json
import sqlite3
from pathlib import Path
from typing import Any

from schema.task_schema import TaskSchema
from utils.cli_style import cyan_text, green_text, yellow_text


TASK_DIR = Path(__file__).resolve().parent
DATABASE_DIR = TASK_DIR.parent / "database"
TASK_DATABASE_PATH = DATABASE_DIR / "tasks.db"
TASK_TABLE_NAME = "tasks"
ALLOWED_TASK_STATUS = {"pending", "in_progress", "complete"}


def get_task_database_path() -> Path:
    return TASK_DATABASE_PATH


def ensure_task_database() -> None:
    DATABASE_DIR.mkdir(parents=True, exist_ok=True)
    with sqlite3.connect(get_task_database_path()) as connection:
        connection.execute(
            f"""
            CREATE TABLE IF NOT EXISTS {TASK_TABLE_NAME} (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                subject TEXT NOT NULL,
                description TEXT NOT NULL,
                status TEXT NOT NULL CHECK(status IN ('pending', 'in_progress', 'complete')),
                owner TEXT,
                blocked_by TEXT NOT NULL
            )
            """
        )
        connection.commit()


def _validate_blocked_by(blocked_by: Any) -> list[int]:
    if not isinstance(blocked_by, list):
        raise ValueError("blocked_by_must_be_list")

    validated_ids: list[int] = []
    for task_id in blocked_by:
        if not isinstance(task_id, int):
            raise ValueError("blocked_by_item_must_be_int")
        validated_ids.append(task_id)

    return validated_ids


def _row_to_task(row: sqlite3.Row) -> TaskSchema:
    return TaskSchema(
        id=int(row["id"]),
        subject=str(row["subject"]),
        description=str(row["description"]),
        status=str(row["status"]),
        owner=None if row["owner"] is None else str(row["owner"]),
        blockedBy=json.loads(str(row["blocked_by"])),
    )


def _get_task_row(task_id: int) -> sqlite3.Row | None:
    ensure_task_database()
    with sqlite3.connect(get_task_database_path()) as connection:
        connection.row_factory = sqlite3.Row
        return connection.execute(
            f"""
            SELECT id, subject, description, status, owner, blocked_by
            FROM {TASK_TABLE_NAME}
            WHERE id = ?
            """,
            (task_id,),
        ).fetchone()


def _render_task_line(task: TaskSchema) -> str:
    line = f"#{task.id} {task.subject}"
    if task.status == "pending":
        return f"○ {line}"
    if task.status == "in_progress":
        return cyan_text(f"● {line}")
    return green_text(f"✓ {line}")


def _print_task_lines(title: str, tasks: list[TaskSchema]) -> None:
    print(yellow_text(title))
    if not tasks:
        print(yellow_text("(空)"))
        return

    for task in tasks:
        print(_render_task_line(task))


def create_task(subject: str, description: str, blocked_by: list[int]) -> TaskSchema:
    ensure_task_database()
    validated_blocked_by = _validate_blocked_by(blocked_by)

    with sqlite3.connect(get_task_database_path()) as connection:
        cursor = connection.execute(
            f"""
            INSERT INTO {TASK_TABLE_NAME} (subject, description, status, owner, blocked_by)
            VALUES (?, ?, ?, ?, ?)
            """,
            (subject, description, "pending", None, json.dumps(validated_blocked_by, ensure_ascii=False)),
        )
        connection.commit()
        task_id = int(cursor.lastrowid)

    return get_task(task_id)


def list_tasks() -> list[TaskSchema]:
    ensure_task_database()
    with sqlite3.connect(get_task_database_path()) as connection:
        connection.row_factory = sqlite3.Row
        rows = connection.execute(
            f"""
            SELECT id, subject, description, status, owner, blocked_by
            FROM {TASK_TABLE_NAME}
            ORDER BY id ASC
            """
        ).fetchall()

    return [_row_to_task(row) for row in rows]


def get_task(task_id: int) -> TaskSchema:
    row = _get_task_row(task_id)
    if row is None:
        raise ValueError("task_not_found")
    return _row_to_task(row)


def _load_task_row_with_connection(
    connection: sqlite3.Connection,
    task_id: int,
) -> sqlite3.Row | None:
    connection.row_factory = sqlite3.Row
    return connection.execute(
        f"""
        SELECT id, subject, description, status, owner, blocked_by
        FROM {TASK_TABLE_NAME}
        WHERE id = ?
        """,
        (task_id,),
    ).fetchone()


def _list_pending_task_rows_with_connection(
    connection: sqlite3.Connection,
) -> list[sqlite3.Row]:
    connection.row_factory = sqlite3.Row
    return connection.execute(
        f"""
        SELECT id, subject, description, status, owner, blocked_by
        FROM {TASK_TABLE_NAME}
        WHERE status = 'pending'
        ORDER BY id ASC
        """
    ).fetchall()


def _can_execute_task_row_with_connection(
    connection: sqlite3.Connection,
    task_row: sqlite3.Row,
) -> bool:
    blocked_by = json.loads(str(task_row["blocked_by"]))
    if not blocked_by:
        return True

    for dependency_id in blocked_by:
        dependency_row = _load_task_row_with_connection(connection, int(dependency_id))
        if dependency_row is None:
            return False
        if str(dependency_row["status"]) != "complete":
            return False

    return True


def claim_task(task_id: int, owner: str = "agent") -> TaskSchema:
    ensure_task_database()
    with sqlite3.connect(get_task_database_path()) as connection:
        cursor = connection.execute(
            f"""
            UPDATE {TASK_TABLE_NAME}
            SET status = ?, owner = ?
            WHERE id = ? AND status = 'pending'
            """,
            ("in_progress", owner, task_id),
        )
        connection.commit()
        if cursor.rowcount != 1:
            raise ValueError("task_not_claimable")

    return get_task(task_id)


def claim_next_available_task(
    owner: str,
    excluded_task_ids: list[int] | None = None,
) -> TaskSchema | None:
    ensure_task_database()
    excluded_ids = set(excluded_task_ids or [])

    with sqlite3.connect(get_task_database_path()) as connection:
        connection.execute("BEGIN IMMEDIATE")
        pending_rows = _list_pending_task_rows_with_connection(connection)

        for pending_row in pending_rows:
            task_id = int(pending_row["id"])
            if task_id in excluded_ids:
                continue
            if not _can_execute_task_row_with_connection(connection, pending_row):
                continue

            cursor = connection.execute(
                f"""
                UPDATE {TASK_TABLE_NAME}
                SET status = ?, owner = ?
                WHERE id = ? AND status = 'pending'
                """,
                ("in_progress", owner, task_id),
            )
            if cursor.rowcount != 1:
                continue

            connection.commit()
            claimed_row = _load_task_row_with_connection(connection, task_id)
            if claimed_row is None:
                return None
            return _row_to_task(claimed_row)

        connection.commit()
    return None


def release_task(task_id: int) -> TaskSchema:
    task = get_task(task_id)
    if task.status != "in_progress":
        raise ValueError("task_not_releasable")

    ensure_task_database()
    with sqlite3.connect(get_task_database_path()) as connection:
        connection.execute(
            f"""
            UPDATE {TASK_TABLE_NAME}
            SET status = ?, owner = ?
            WHERE id = ?
            """,
            ("pending", None, task_id),
        )
        connection.commit()

    return get_task(task_id)


def can_execute_task(task_id: int) -> bool:
    task = get_task(task_id)
    blocked_by = task.blockedBy
    if not blocked_by:
        return True

    for dependency_id in blocked_by:
        try:
            dependency_task = get_task(int(dependency_id))
        except ValueError:
            return False
        if dependency_task.status != "complete":
            return False

    return True


def complete_task(task_id: int) -> dict[str, Any]:
    task = get_task(task_id)
    if task.status != "in_progress":
        raise ValueError("task_not_completable")

    ensure_task_database()
    with sqlite3.connect(get_task_database_path()) as connection:
        connection.execute(
            f"""
            UPDATE {TASK_TABLE_NAME}
            SET status = ?
            WHERE id = ?
            """,
            ("complete", task_id),
        )
        connection.commit()

    completed_task = get_task(task_id)

    pending_tasks = [task_item for task_item in list_tasks() if task_item.status == "pending" and task_item.blockedBy]
    unblocked_tasks: list[TaskSchema] = []
    for pending_task in pending_tasks:
        if can_execute_task(int(pending_task.id)):
            unblocked_tasks.append(pending_task)

    print(yellow_text(f"完成任务 {completed_task.subject}"))
    if unblocked_tasks:
        print(yellow_text("解锁任务"))
        for task_item in unblocked_tasks:
            print(_render_task_line(task_item))

    messages = [f"完成任务 {completed_task.subject}"]
    if unblocked_tasks:
        messages.append("解锁任务:")
        messages.extend(_render_task_line(task_item) for task_item in unblocked_tasks)

    return {
        "completed_task": completed_task.model_dump(),
        "unblocked_tasks": [task_item.model_dump() for task_item in unblocked_tasks],
        "message": "\n".join(messages),
    }


def delete_task(task_id: int) -> TaskSchema:
    task = get_task(task_id)
    if task.status != "complete":
        raise ValueError("task_not_deletable")

    ensure_task_database()
    with sqlite3.connect(get_task_database_path()) as connection:
        connection.execute(
            f"""
            DELETE FROM {TASK_TABLE_NAME}
            WHERE id = ?
            """,
            (task_id,),
        )
        connection.commit()

    print(yellow_text(f"删除任务 {task.subject}"))
    return task


def get_task_list_lines(tasks: list[TaskSchema]) -> list[str]:
    return [_render_task_line(task) for task in tasks]


def print_task_list(tasks: list[TaskSchema]) -> None:
    _print_task_lines("当前task列表", tasks)
