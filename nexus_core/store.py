"""SQLite-backed durable storage for Nexus tasks and execution events."""

from __future__ import annotations

import json
import os
import sqlite3
from pathlib import Path
from typing import Any

from .models import ExecutionEvent, Task, TaskStatus

_SCHEMA_VERSION = 3


class StoreError(RuntimeError):
    """Raised when durable Nexus state cannot be read or written safely."""


class StoreConflictError(StoreError):
    """Raised when a task revision no longer matches the persisted revision."""


class SQLiteStore:
    """Local-first SQLite store with atomic task/event commits.

    The store owns one connection. Use it as a context manager or call close().
    New database files are owner-only; existing permissions are not modified.
    """

    def __init__(self, path: str | Path) -> None:
        self.path = ":memory:" if str(path) == ":memory:" else str(Path(path).expanduser())
        if self.path != ":memory:":
            db_path = Path(self.path)
            db_path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
            try:
                descriptor = os.open(db_path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
            except FileExistsError:
                pass
            else:
                os.close(descriptor)
        try:
            self._connection = sqlite3.connect(self.path, timeout=10.0)
            self._connection.row_factory = sqlite3.Row
            self._connection.execute("PRAGMA foreign_keys = ON")
            if self.path != ":memory:":
                self._connection.execute("PRAGMA journal_mode = WAL")
            self._migrate()
        except (OSError, sqlite3.Error) as exc:
            raise StoreError(f"Unable to initialize Nexus SQLite store: {exc}") from exc

    def __enter__(self) -> "SQLiteStore":
        return self

    def __exit__(self, *_: object) -> None:
        self.close()

    def close(self) -> None:
        self._connection.close()

    def commit(
        self, task: Task, event: ExecutionEvent, *,
        approval_nonce: str | None = None, expected_revision: int | None = None,
    ) -> None:
        """Atomically persist task/event state with optional revision compare-and-swap."""
        try:
            if expected_revision is None and task.revision != 0:
                raise StoreError("New tasks must start at revision 0")
            if expected_revision is not None and task.revision != expected_revision + 1:
                raise StoreError("Task updates must increment the expected revision by exactly one")
            task_values = self._task_values(task)
            event_values = self._event_values(event)
            with self._connection:
                if approval_nonce is not None:
                    self._connection.execute(
                        """INSERT INTO approval_nonces (nonce, task_id, consumed_at)
                        VALUES (?, ?, datetime('now'))""",
                        (approval_nonce, task.id),
                    )
                if expected_revision is None:
                    self._connection.execute(
                        """INSERT INTO tasks (
                            id, project_id, objective, acceptance_criteria, dependencies,
                            required_permissions, side_effects, status, created_at,
                            updated_at, metadata, revision, contract_version
                        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                        task_values,
                    )
                else:
                    cursor = self._connection.execute(
                        """UPDATE tasks SET
                            project_id=?, objective=?, acceptance_criteria=?, dependencies=?,
                            required_permissions=?, side_effects=?, status=?, created_at=?,
                            updated_at=?, metadata=?, revision=?, contract_version=?
                        WHERE id=? AND revision=?""",
                        (*task_values[1:], task.id, expected_revision),
                    )
                    if cursor.rowcount != 1:
                        raise StoreConflictError(
                            f"Task {task.id} changed concurrently; expected revision {expected_revision}"
                        )
                self._connection.execute(
                    """INSERT INTO execution_events (
                        task_id, event_type, actor, outcome, timestamp, evidence,
                        contract_version
                    ) VALUES (?, ?, ?, ?, ?, ?, ?)""",
                    event_values,
                )
        except (sqlite3.Error, TypeError, ValueError) as exc:
            raise StoreError(f"Unable to commit Nexus task/event: {exc}") from exc

    def get_task(self, task_id: str) -> Task | None:
        try:
            row = self._connection.execute("SELECT * FROM tasks WHERE id = ?", (task_id,)).fetchone()
            return self._task_from_row(row) if row else None
        except (sqlite3.Error, TypeError, ValueError, KeyError) as exc:
            raise StoreError(f"Unable to load Nexus task {task_id}: {exc}") from exc

    def list_tasks(self, *, project_id: str | None = None) -> tuple[Task, ...]:
        try:
            if project_id is None:
                rows = self._connection.execute("SELECT * FROM tasks ORDER BY created_at, id").fetchall()
            else:
                rows = self._connection.execute(
                    "SELECT * FROM tasks WHERE project_id = ? ORDER BY created_at, id",
                    (project_id,),
                ).fetchall()
            return tuple(self._task_from_row(row) for row in rows)
        except (sqlite3.Error, TypeError, ValueError, KeyError) as exc:
            raise StoreError(f"Unable to list Nexus tasks: {exc}") from exc

    def list_events(self, *, task_id: str | None = None) -> tuple[ExecutionEvent, ...]:
        try:
            if task_id is None:
                rows = self._connection.execute("SELECT * FROM execution_events ORDER BY id").fetchall()
            else:
                rows = self._connection.execute(
                    "SELECT * FROM execution_events WHERE task_id = ? ORDER BY id",
                    (task_id,),
                ).fetchall()
            return tuple(self._event_from_row(row) for row in rows)
        except (sqlite3.Error, TypeError, ValueError, KeyError) as exc:
            raise StoreError(f"Unable to list Nexus events: {exc}") from exc

    def _migrate(self) -> None:
        version = self._connection.execute("PRAGMA user_version").fetchone()[0]
        if version > _SCHEMA_VERSION:
            raise StoreError(
                f"Database schema version {version} is newer than supported {_SCHEMA_VERSION}"
            )
        if version == 0:
            with self._connection:
                self._connection.executescript(
                    """CREATE TABLE tasks (
                        id TEXT PRIMARY KEY,
                        project_id TEXT NOT NULL,
                        objective TEXT NOT NULL,
                        acceptance_criteria TEXT NOT NULL,
                        dependencies TEXT NOT NULL,
                        required_permissions TEXT NOT NULL,
                        side_effects TEXT NOT NULL,
                        status TEXT NOT NULL,
                        created_at TEXT NOT NULL,
                        updated_at TEXT NOT NULL,
                        metadata TEXT NOT NULL,
                        contract_version TEXT NOT NULL
                    );
                    CREATE INDEX idx_tasks_project_created
                        ON tasks(project_id, created_at, id);
                    CREATE TABLE execution_events (
                        id INTEGER PRIMARY KEY AUTOINCREMENT,
                        task_id TEXT NOT NULL REFERENCES tasks(id),
                        event_type TEXT NOT NULL,
                        actor TEXT NOT NULL,
                        outcome TEXT NOT NULL,
                        timestamp TEXT NOT NULL,
                        evidence TEXT NOT NULL,
                        contract_version TEXT NOT NULL
                    );
                    CREATE INDEX idx_events_task_id ON execution_events(task_id, id);
                    PRAGMA user_version = 1;"""
                )
            version = 1
        if version == 1:
            with self._connection:
                self._connection.executescript(
                    """CREATE TABLE approval_nonces (
                        nonce TEXT PRIMARY KEY,
                        task_id TEXT NOT NULL REFERENCES tasks(id),
                        consumed_at TEXT NOT NULL
                    );
                    CREATE INDEX idx_approval_nonces_task ON approval_nonces(task_id);
                    PRAGMA user_version = 2;"""
                )
            version = 2
        if version == 2:
            with self._connection:
                self._connection.execute(
                    "ALTER TABLE tasks ADD COLUMN revision INTEGER NOT NULL DEFAULT 0"
                )
                self._connection.execute("PRAGMA user_version = 3")

    @staticmethod
    def _json(value: Any) -> str:
        return json.dumps(value, sort_keys=True, separators=(",", ":"))

    @classmethod
    def _task_values(cls, task: Task) -> tuple[Any, ...]:
        return (
            task.id, task.project_id, task.objective,
            cls._json(task.acceptance_criteria), cls._json(task.dependencies),
            cls._json(sorted(task.required_permissions)), cls._json(task.side_effects),
            task.status.value, task.created_at.isoformat(), task.updated_at.isoformat(),
            cls._json(dict(task.metadata)), task.revision, task.contract_version,
        )

    @classmethod
    def _event_values(cls, event: ExecutionEvent) -> tuple[Any, ...]:
        return (
            event.task_id, event.event_type, event.actor, event.outcome,
            event.timestamp.isoformat(), cls._json(event.evidence), event.contract_version,
        )

    @staticmethod
    def _task_from_row(row: sqlite3.Row) -> Task:
        from datetime import datetime

        return Task(
            id=row["id"], project_id=row["project_id"], objective=row["objective"],
            acceptance_criteria=tuple(json.loads(row["acceptance_criteria"])),
            dependencies=tuple(json.loads(row["dependencies"])),
            required_permissions=frozenset(json.loads(row["required_permissions"])),
            side_effects=tuple(json.loads(row["side_effects"])),
            status=TaskStatus(row["status"]),
            created_at=datetime.fromisoformat(row["created_at"]),
            updated_at=datetime.fromisoformat(row["updated_at"]),
            metadata=json.loads(row["metadata"]), revision=row["revision"],
            contract_version=row["contract_version"],
        )

    @staticmethod
    def _event_from_row(row: sqlite3.Row) -> ExecutionEvent:
        from datetime import datetime

        return ExecutionEvent(
            task_id=row["task_id"], event_type=row["event_type"], actor=row["actor"],
            outcome=row["outcome"], timestamp=datetime.fromisoformat(row["timestamp"]),
            evidence=tuple(json.loads(row["evidence"])),
            contract_version=row["contract_version"],
        )
