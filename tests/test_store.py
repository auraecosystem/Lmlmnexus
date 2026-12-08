from __future__ import annotations

import os
import sqlite3
import tempfile
import unittest
from dataclasses import replace
from pathlib import Path

from nexus_core import ExecutionEvent, SQLiteStore, StoreError, TaskEngine, TaskStatus


class SQLiteStoreTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tempdir = tempfile.TemporaryDirectory()
        self.db_path = Path(self.tempdir.name) / "nexus.db"
        self.store = SQLiteStore(self.db_path)
        self.engine = TaskEngine(store=self.store)

    def tearDown(self) -> None:
        self.store.close()
        self.tempdir.cleanup()

    def test_task_and_events_survive_engine_restart(self) -> None:
        task = self.engine.create_task(project_id="p1", objective="Persist this task", acceptance_criteria=["Stored"])
        self.engine.plan(task.id)
        self.store.close()
        reopened = SQLiteStore(self.db_path)
        try:
            restored = TaskEngine(store=reopened)
            self.assertEqual(restored.get_task(task.id).status, TaskStatus.PLANNED)
            self.assertEqual(len(restored.events(task_id=task.id)), 2)
        finally:
            reopened.close()

    def test_task_and_event_commit_atomically(self) -> None:
        task = self.engine.create_task(project_id="p1", objective="Atomicity", acceptance_criteria=["No partial writes"])
        self.engine.plan(task.id)
        self.assertEqual(self.store.get_task(task.id).status, TaskStatus.PLANNED)
        self.assertEqual(len(self.store.list_events(task_id=task.id)), 2)

    def test_approval_nonce_is_consumed_atomically_and_persistently(self) -> None:
        task = self.engine.create_task(project_id="p1", objective="Approval nonce", acceptance_criteria=["Unique"])
        event = ExecutionEvent(task_id=task.id, event_type="task.approved", actor="reviewer", outcome="approved")
        self.store.commit(task, event, approval_nonce="globally-unique-nonce")
        self.store.close()
        reopened = SQLiteStore(self.db_path)
        try:
            with self.assertRaises(StoreError):
                reopened.commit(task, event, approval_nonce="globally-unique-nonce")
            self.assertEqual(len(reopened.list_events(task_id=task.id)), 2)
        finally:
            reopened.close()
        self.store = SQLiteStore(":memory:")
        self.engine = TaskEngine(store=self.store)

    def test_new_database_file_is_owner_only(self) -> None:
        self.assertEqual(os.stat(self.db_path).st_mode & 0o777, 0o600)

    def test_project_scoped_listing(self) -> None:
        self.engine.create_task(project_id="p1", objective="A", acceptance_criteria=["A"])
        self.engine.create_task(project_id="p2", objective="B", acceptance_criteria=["B"])
        self.assertEqual(len(self.store.list_tasks(project_id="p1")), 1)

    def test_non_json_metadata_rejects_commit(self) -> None:
        task = self.engine.create_task(project_id="p1", objective="Metadata", acceptance_criteria=["Serializable"])
        bad_task = replace(task, metadata={"bad": object()})
        event = ExecutionEvent(task_id=task.id, event_type="test", actor="test", outcome="bad metadata")
        with self.assertRaises(StoreError):
            self.store.commit(bad_task, event)
        self.assertEqual(self.engine.get_task(task.id), task)
        self.assertEqual(len(self.engine.events(task_id=task.id)), 1)

    def test_engine_memory_is_not_advanced_when_storage_fails(self) -> None:
        class FailingStore:
            def commit(self, task, event):
                raise StoreError("simulated disk failure")
            def list_tasks(self, *, project_id=None):
                return ()
            def list_events(self, *, task_id=None):
                return ()
            def get_task(self, task_id):
                return None

        engine = TaskEngine(store=FailingStore())
        with self.assertRaises(StoreError):
            engine.create_task(project_id="p", objective="not committed", acceptance_criteria=["No phantom state"])
        self.assertEqual(engine.list_tasks(), ())
        self.assertEqual(engine.events(), ())

    def test_future_schema_version_is_rejected(self) -> None:
        self.store.close()
        connection = sqlite3.connect(self.db_path)
        connection.execute("PRAGMA user_version = 99")
        connection.close()
        with self.assertRaises(StoreError):
            SQLiteStore(self.db_path)
        self.store = SQLiteStore(":memory:")


if __name__ == "__main__":
    unittest.main()
