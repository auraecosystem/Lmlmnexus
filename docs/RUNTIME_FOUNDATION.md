# Nexus Runtime Foundation

## Scope

The executable foundation provides:

1. **Task engine** — project-scoped tasks, validated lifecycle transitions, dependencies, and structured events.
2. **Capability registry** — versioned capability declarations with health-gated resolution.
3. **Policy engine** — fail-closed permission evaluation and explicit approval gates.
4. **SQLite persistence** — optional durable task/event storage with atomic commits and schema versioning.

The package targets Python 3.11+ and uses only the Python standard library at runtime.

## Task lifecycle

Supported states:

`proposed → planned → ready → running → verifying → succeeded`

Policy and failure branches include `awaiting_approval`, `blocked`, `failed`, and `cancelled`. Invalid transitions are rejected. A task cannot become ready from `awaiting_approval` without the explicit `TaskEngine.approve(..., approved=True)` path. Dependencies must be successful before dependent work is admitted or started.

## Capability lifecycle

Capability declarations include an identifier, version, domain, input/output schema references, permissions, status, and health. Registration rejects duplicate identifiers and incomplete schema references. Resolution is restricted to enabled, healthy capabilities.

The registry remains in-memory. It does not load plugins, invoke model adapters, or execute tools.

## Persistence

`SQLiteStore` is an optional local persistence adapter. Pass an instance to `TaskEngine(store=...)` to restore tasks and events at startup and persist each task mutation together with its event in one SQLite transaction.

- Uses only Python's `sqlite3` module; no external database service is required.
- Uses parameterized SQL, foreign keys, project/task and event/task indexes, and a schema version (`PRAGMA user_version`).
- Uses WAL for file-backed databases to improve reader/writer coexistence.
- Creates new database files with owner-only permissions (`0600`) and attempts to create the containing directory with owner-only permissions (`0700`). Existing permissions are not changed automatically.
- Rejects databases with a schema version newer than the adapter supports.
- Serializes task metadata as JSON. Non-JSON-serializable metadata fails the commit rather than being silently dropped.
- Commits durable state before updating the engine's in-memory view, preventing a failed write from appearing successful in memory.

Example:

```python
from nexus_core import SQLiteStore, TaskEngine

with SQLiteStore(".nexus/state.db") as store:
    engine = TaskEngine(store=store)
    task = engine.create_task(
        project_id="my-project",
        objective="Inspect the repository",
        acceptance_criteria=["Findings are recorded"],
    )
```

The database contains task descriptions, acceptance criteria, metadata, and execution events. Store it in a private application data directory, exclude it from version control, and define backups/retention before production use. SQLite does not encrypt database contents or provide distributed task coordination.

See [SQLite Storage](SQLITE_STORAGE.md) for the storage contract and operational limits.

## Policy behavior

Policy evaluation is fail-closed:

- Any missing required permission denies admission.
- Declared side effects require explicit approval.
- Repository writes, filesystem writes, deployments, financial actions, and blockchain transactions require explicit approval even when their permissions are granted.
- Approval is represented as an explicit decision; the core does not infer approval from user identity or environment state.

This is an initial policy primitive, not a complete identity, authorization, or audit service.

## Events

Task creation and state transitions produce structured events with task ID, event type, actor, outcome, timestamp, evidence, and contract version. With `SQLiteStore`, events survive process restarts and are appended atomically with their associated task state. Without a store, state remains in memory only.

## Non-goals and limitations

This milestone does **not** provide:

- LMLM model inference or model loading;
- automatic capability invocation or routing;
- arbitrary code or shell execution;
- distributed scheduling, retries, or a multi-process task lease protocol;
- production identity, credential management, or policy administration;
- database encryption, backup orchestration, or retention enforcement;
- sandboxing or deployment functionality.

The task engine must not be treated as an execution sandbox.

## Verification

Run:

```bash
python -m unittest discover -s tests -v
```

GitHub Actions runs the same command with Python 3.11. The repository uses Git's SHA-256 object format; the workflow configures the runner's default object format before checkout.
