"""Dependency-aware task lifecycle engine with optional durable storage."""

from __future__ import annotations

from dataclasses import replace
from threading import RLock
from typing import Protocol
from uuid import uuid4

from .models import ApprovalGrant, ExecutionEvent, PolicyDecision, Task, TaskStatus, utc_now
from .policy import task_scope_digest, verify_decision
from .store import StoreConflictError


class TaskError(ValueError):
    """Raised for invalid task definitions or lifecycle transitions."""


class ApprovalVerifier(Protocol):
    """Validates grant signatures, issuer trust, identity and authorization."""
    def verify(self, grant: ApprovalGrant) -> bool: ...


class TaskStore(Protocol):
    def commit(
        self, task: Task, event: ExecutionEvent, *,
        approval_nonce: str | None = None, expected_revision: int | None = None,
    ) -> None: ...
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

    def __init__(self, store: TaskStore | None = None, *, approval_verifier: ApprovalVerifier | None = None) -> None:
        self._store = store
        self._approval_verifier = approval_verifier
        self._approval_lock = RLock()
d        self._transition_lock = RLock()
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

    def approve(self, task_id: str, grant: ApprovalGrant) -> Task:
        """Apply a signed assertion validated by the configured trust adapter.

        Identity proofing, signature verification, issuer trust and principal
        authorization belong to the injected verifier; this engine does not
        authenticate humans itself.
        """
        with self._approval_lock:
            task = self.get_task(task_id)
            if task.status is not TaskStatus.AWAITING_APPROVAL:
                raise TaskError("Only tasks awaiting approval can be approved")
            verifier = self._approval_verifier
            if verifier is None:
                raise TaskError("No approval verifier is configured")
            now = utc_now()
            if not all((grant.principal_id.strip(), grant.issuer.strip(), grant.nonce.strip(), grant.signature.strip())):
                raise TaskError("Approval grant identity, issuer, nonce and signature are required")
            expected_scope = task_scope_digest(task.id, task.required_permissions, task.side_effects)
            if grant.task_id != task.id or grant.scope_digest != expected_scope:
                raise TaskError("Approval grant is scoped to a different task or permission set")
            if grant.issued_at.tzinfo is None or grant.expires_at.tzinfo is None:
                raise TaskError("Approval grant timestamps must be timezone-aware")
            if grant.issued_at > now or grant.expires_at <= now or grant.expires_at <= grant.issued_at:
                raise TaskError("Approval grant is expired or has invalid time bounds")
            if any(f"approval_nonce:{grant.nonce}" in event.evidence for event in self._events):
                raise TaskError("Approval grant nonce has already been used")
            try:
                verified = verifier.verify(grant)
            except Exception as exc:
                raise TaskError("Approval verifier failed closed") from exc
            if not verified:
                raise TaskError("Approval grant signature or authorization is invalid")
            self._ensure_dependencies_succeeded(task)
            evidence = (
                f"approval_issuer:{grant.issuer}",
                f"approval_principal:{grant.principal_id}",
                f"approval_nonce:{grant.nonce}",
                f"approval_scope:{grant.scope_digest}",
                f"approval_expires_at:{grant.expires_at.isoformat()}",
            )
            try:
                return self._transition(
                    task_id, TaskStatus.READY, actor=grant.principal_id,
                    outcome="verified explicit approval granted",
                    _approval_authorized=True, evidence=evidence,
                    approval_nonce=grant.nonce,
                )
            except Exception as exc:
                raise TaskError(
                    "Approval grant could not be committed; its nonce may already be consumed"
                ) from exc

    def transition(
        self, task_id: str, target: TaskStatus, *, actor: str = "orchestrator",
        outcome: str = "transition accepted",
    ) -> Task:
        """Perform an ordinary lifecycle transition; approval is never caller-settable."""
        return self._transition(task_id, target, actor=actor, outcome=outcome)

    def _transition(
        self, task_id: str, target: TaskStatus, *, actor: str,
        outcome: str, _approval_authorized: bool = False, evidence: tuple[str, ...] = (),
        approval_nonce: str | None = None,
    ) -> Task:
        with self._transition_lock:
            return self._apply_transition(
                task_id, target, actor=actor, outcome=outcome,
                _approval_authorized=_approval_authorized, evidence=evidence,
                approval_nonce=approval_nonce,
            )

    def _apply_transition(
        self, task_id: str, target: TaskStatus, *, actor: str,
        outcome: str, _approval_authorized: bool, evidence: tuple[str, ...],
        approval_nonce: str | None,
    ) -> Task:
        current = self.get_task(task_id)
        if target not in _ALLOWED_TRANSITIONS[current.status]:
            raise TaskError(f"Invalid task transition: {current.status.value} -> {target.value}")
        if current.status is TaskStatus.AWAITING_APPROVAL and target is TaskStatus.READY and not _approval_authorized:
            raise TaskError("An explicit approval is required before a task can become ready")
        if target is TaskStatus.RUNNING:
            self._ensure_dependencies_succeeded(current)
        updated = replace(
            current, status=target, updated_at=utc_now(), revision=current.revision + 1
        )
        event = ExecutionEvent(task_id=task_id, event_type=f"task.{target.value}", actor=actor, outcome=outcome, evidence=evidence)
        self._commit(
            updated, event, approval_nonce=approval_nonce,
            expected_revision=current.revision,
        )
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

    def _commit(
        self, task: Task, event: ExecutionEvent, *,
        approval_nonce: str | None = None, expected_revision: int | None = None,
    ) -> None:
        # Persist first: a storage failure must not mutate the in-memory view.
        if self._store is not None:
            if expected_revision is None and approval_nonce is None:
                self._store.commit(task, event)
            else:
                try:
                    self._store.commit(
                        task, event, approval_nonce=approval_nonce,
                        expected_revision=expected_revision,
                    )
                except StoreConflictError as exc:
                    # Refresh the local snapshot so callers cannot keep acting on
                    # stale task or dependency state after a rejected write.
                    self._tasks = {item.id: item for item in self._store.list_tasks()}
                    self._events = list(self._store.list_events())
                    raise TaskError(
                        "Task state changed concurrently; local state was refreshed. "
                        "Re-evaluate policy and retry against the current task revision"
                    ) from exc
        self._tasks[task.id] = task
        self._events.append(event)
