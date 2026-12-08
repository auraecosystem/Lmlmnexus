"""Versioned, dependency-free domain contracts for LMLM Nexus."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import StrEnum
from typing import Any, Mapping

CONTRACT_VERSION = "1.0"


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


class TaskStatus(StrEnum):
    PROPOSED = "proposed"
    PLANNED = "planned"
    AWAITING_APPROVAL = "awaiting_approval"
    READY = "ready"
    RUNNING = "running"
    VERIFYING = "verifying"
    SUCCEEDED = "succeeded"
    FAILED = "failed"
    BLOCKED = "blocked"
    CANCELLED = "cancelled"


class CapabilityStatus(StrEnum):
    PLANNED = "planned"
    IMPLEMENTED = "implemented"
    ENABLED = "enabled"
    DEGRADED = "degraded"
    DISABLED = "disabled"


@dataclass(frozen=True, slots=True)
class Task:
    id: str
    project_id: str
    objective: str
    acceptance_criteria: tuple[str, ...]
    dependencies: tuple[str, ...] = ()
    required_permissions: frozenset[str] = frozenset()
    side_effects: tuple[str, ...] = ()
    status: TaskStatus = TaskStatus.PROPOSED
    created_at: datetime = field(default_factory=utc_now)
    updated_at: datetime = field(default_factory=utc_now)
    metadata: Mapping[str, Any] = field(default_factory=dict)
    revision: int = 0
    contract_version: str = CONTRACT_VERSION


@dataclass(frozen=True, slots=True)
class Capability:
    id: str
    version: str
    domain: str
    input_schema: str
    output_schema: str
    permissions: frozenset[str] = frozenset()
    status: CapabilityStatus = CapabilityStatus.IMPLEMENTED
    healthy: bool = False
    contract_version: str = CONTRACT_VERSION


@dataclass(frozen=True, slots=True)
class PolicyDecision:
    allowed: bool
    requires_approval: bool
    reason: str
    missing_permissions: frozenset[str] = frozenset()
    policy_version: str = "1.0"
    task_id: str | None = None
    scope_digest: str | None = None
    proof: str | None = None


@dataclass(frozen=True, slots=True)
class ApprovalGrant:
    """Signed, task-scoped approval assertion from an external identity service."""

    principal_id: str
    issuer: str
    task_id: str
    scope_digest: str
    issued_at: datetime
    expires_at: datetime
    nonce: str
    signature: str
    key_id: str = "default"


@dataclass(frozen=True, slots=True)
class ExecutionEvent:
    task_id: str
    event_type: str
    actor: str
    outcome: str
    timestamp: datetime = field(default_factory=utc_now)
    evidence: tuple[str, ...] = ()
    contract_version: str = CONTRACT_VERSION
