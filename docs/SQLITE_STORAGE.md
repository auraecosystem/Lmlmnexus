# SQLite Persistence Adapter

## Contract

`SQLiteStore` implements the task-store contract consumed by `TaskEngine`. It restores the task/event snapshot when the engine starts and persists each task state change together with its corresponding event in a single SQLite transaction.

## Data model

- `tasks`: current task state, including project, criteria, dependency IDs, permissions, side effects, metadata, timestamps, status, and contract version.
- `execution_events`: append-only event history linked to tasks by a foreign key.
- `PRAGMA user_version`: schema migration version.

Indexes support project-scoped task listing and task-scoped event retrieval.

## Consistency and failure behavior

The store performs task upsert and event append inside one transaction. `TaskEngine` calls the store before updating its in-memory dictionaries. If serialization or SQLite persistence fails, the task/event pair is not committed and the in-memory view is not advanced.

## Local security

New database files are created with mode `0600`; the adapter attempts to create the parent directory with mode `0700`. Existing permissions are deliberately not modified. SQLite does not encrypt the database, so use a private application data directory, protect backups, and do not commit database files to Git.

## Example

```python
from nexus_core import SQLiteStore, TaskEngine

with SQLiteStore(".nexus/state.db") as store:
    engine = TaskEngine(store=store)
```

## Current limits

This adapter is designed for a single Nexus process with SQLite-managed locking. It is not a distributed database, job queue, task-lease manager, backup system, or retention policy. Production deployments need explicit backup, restore, access-control, and migration procedures.
