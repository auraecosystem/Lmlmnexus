"""Dependency-aware task lifecycle engine with optional durable storage."""

from __future__ import annotations

from dataclasses import replace
from typing import Protocol
from uuid import uuid4

from .models import ExecutionEvent, PolicyDecision, Task, TaskStatus, utc_now
from .policy import verify_decision


class TaskError(ValueError):
    """Raised for invalid task definitions or lifecycle transitions."""


class TaskStore(Protocol):
    def commit(self, task: Task, event: ExecutionEvent) -> None: ...
    def get_task(self, task_id: str) -> Task | None: ...
    def list_tasks(self, *, project_id: str | None = None) -> tuple[Task, ...]: ...
    def list_events(self, *, task_id: str | None = None) -> tuple[ExecutionEvent, ...]: ...


_ALLOWED_TRANSITIONS: dict[TaskStatus, frozenset[TaskStatus]] = {
    TaskStatus.PROPOSED: frozenset({TaskStatus.PLANNED, TaskStatus.CANCELLED}),
    TaskStatus.PLANNED: frozenset({TaskStatus.AWAITING_APPROVAL, TaskStatus.READY, TaskStatus.BLOCKED, TaskStatus.CANCELLED}),
    TaskStatus.AWAITING_APPROVAL: frozenset({TaskStatus.READY, TaskStatus.BLOCKED, TaskStatus.CANCELLED}),
    TaskStatus.READY: frozenset({TaskStatus.RUNNING, TaskStatus.BLOCKED, TaskStatus.CANCELLED}),
    TaskStatus.RUNNING: frozenset({TaskStatus.VERIFYING, TaskStatus.FAILED, TaskStatus.BLOCKED, TaskStatus.CANCELLED}),
    TaskStatus.VERIFYING: frozenset({TaskStatus.SUCCEEDED, TaskStatus.FAILED, TaskStatus.BLOCKED, TaskStatus.CANCELLED}),
    TaskStatus.BLOCKED: frozenset({TaskStatus.PLANNED, TaskStatus.CANCELLED}),
    TaskStatus.FAILED: frozenset({TaskStatus.PLANNED, TaskStatus.CANCELLED}),
    TaskStatus.SUCCEEDED: frozenset(),
    TaskStatus.CANCELLED: frozenset(),
}


class TaskEngine:
    """Tracks tasks; optional store restores state and persists each mutation."""

    def __init__(self, store: TaskStore | None = None) -> None:
        self._store = store
        self._tasks: dict[str, Task] = {}
        self._events: list[ExecutionEvent] = []
        if store is not None:
            self._tasks = {task.id: task for task in store.list_tasks()}
            self._events = list(store.list_events())

    def create_task(
        self, *, project_id: str, objective: str,
        acceptance_criteria: tuple[str, ...] | list[str],
        dependencies: tuple[str, ...] | list[str] = (),
        required_permissions: frozenset[str] | set[str] = frozenset(),
        side_effects: tuple[str, ...] | list[str] = (),
    ) -> Task:
        if not project_id.strip() or not objective.strip():
            raise TaskError("project_id and objective are required")
        criteria = tuple(item.strip() for item in acceptance_criteria if item.strip())
        if not criteria:
            raise TaskError("At least one acceptance criterion is required")
        dependency_ids = tuple(dict.fromkeys(dependencies))
        if any(item not in self._tasks for item in dependency_ids):
            raise TaskError("Every dependency must reference an existing task")
        task = Task(
            id=str(uuid4()), project_id=project_id, objective=objective.strip(),
            acceptance_criteria=criteria, dependencies=dependency_ids,
            required_permissions=frozenset(required_permissions), side_effects=tuple(side_effects),
        )
        event = ExecutionEvent(task_id=task.id, event_type="task.created", actor="task_engine", outcome="accepted")
        self._commit(task, event)
        return task

    def get_task(self, task_id: str) -> Task:
        try:
            return self._tasks[task_id]
        except KeyError as exc:
            raise TaskError(f"Unknown task: {task_id}") from exc

    def list_tasks(self, *, project_id: str | None = None) -> tuple[Task, ...]:
        tasks = self._tasks.values()
        if project_id is not None:
            tasks = (task for task in tasks if task.project_id == project_id)
        return tuple(sorted(tasks, key=lambda task: (task.created_at, task.id)))

    def plan(self, task_id: str) -> Task:
        return self.transition(task_id, TaskStatus.PLANNED, actor="planner")

    def admit(self, task_id: str, decision: PolicyDecision) -> Task:
        task = self.get_task(task_id)
        if task.status is not TaskStatus.PLANNED:
            raise TaskError("Only planned tasks can be admitted")
        if not verify_decision(
            decision, task_id=task.id,
            required_permissions=task.required_permissions,
            side_effects=task.side_effects,
        ):
            raise TaskError("Policy decision is invalid, untrusted, stale, or scoped to another task")
        if not decision.allowed:
            target = TaskStatus.AWAITING_APPROVAL if decision.requires_approval else TaskStatus.BLOCKED
            return self.transition(task_id, target, actor="policy_engine", outcome=decision.reason)
        self._ensure_dependencies_succeeded(task)
        return self.transition(task_id, TaskStatus.READY, actor="policy_engine", outcome=decision.reason)

    def approve(self, task_id: str, *, approved: bool, actor: str = "human_approver") -> Task:
        """Apply an approval supplied by a trusted integration boundary.

        The caller must authenticate the approver and authorize this decision.
        This method does not itself authenticate a human or verify credentials.
        """
        task = self.get_task(task_id)
        if task.status is not TaskStatus.AWAITING_APPROVAL:
            raise TaskError("Only tasks awaiting approval can be approved")
        if not approved:
            return self.transition(task_id, TaskStatus.BLOCKED, actor=actor, outcome="approval denied")
        self._ensure_dependencies_succeeded(task)
        return self._transition(
            task_id, TaskStatus.READY, actor=actor,
            outcome="explicit approval granted", _approval_authorized=True,
        )

    def transition(
        self, task_id: str, target: TaskStatus, *, actor: str = "orchestrator",
        outcome: str = "transition accepted",
    ) -> Task:
        """Perform an ordinary lifecycle transition; approval is never caller-settable."""
        return self._transition(task_id, target, actor=actor, outcome=outcome)

    def _transition(
        self, task_id: str, target: TaskStatus, *, actor: str,
        outcome: str, _approval_authorized: bool = False,
    ) -> Task:
        current = self.get_task(task_id)
        if target not in _ALLOWED_TRANSITIONS[current.status]:
            raise TaskError(f"Invalid task transition: {current.status.value} -> {target.value}")
        if current.status is TaskStatus.AWAITING_APPROVAL and target is TaskStatus.READY and not _approval_authorized:
            raise TaskError("An explicit approval is required before a task can become ready")
        if target is TaskStatus.RUNNING:
            self._ensure_dependencies_succeeded(current)
        updated = replace(current, status=target, updated_at=utc_now())
        event = ExecutionEvent(task_id=task_id, event_type=f"task.{target.value}", actor=actor, outcome=outcome)
        self._commit(updated, event)
        return updated

    def ready_tasks(self, *, project_id: str | None = None) -> tuple[Task, ...]:
        return tuple(
            task for task in self.list_tasks(project_id=project_id)
            if task.status is TaskStatus.PLANNED
            and all(self.get_task(dep).status is TaskStatus.SUCCEEDED for dep in task.dependencies)
        )

    def events(self, *, task_id: str | None = None) -> tuple[ExecutionEvent, ...]:
        if task_id is None:
            return tuple(self._events)
        return tuple(event for event in self._events if event.task_id == task_id)

    def _ensure_dependencies_succeeded(self, task: Task) -> None:
        incomplete = [dep for dep in task.dependencies if self.get_task(dep).status is not TaskStatus.SUCCEEDED]
        if incomplete:
            raise TaskError(f"Dependencies are not complete: {', '.join(incomplete)}")

    def _commit(self, task: Task, event: ExecutionEvent) -> None:
        # Persist first: a storage failure must not mutate the in-memory view.
        if self._store is not None:
            self._store.commit(task, event)
        self._tasks[task.id] = task
        self._events.append(event)
