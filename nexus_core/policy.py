"""Fail-closed, task-bound permission evaluation for admission."""

from __future__ import annotations

import hashlib
import hmac
import json
import secrets
from collections.abc import Iterable

from .models import PolicyDecision

_APPROVAL_PREFIXES = ("repository.write", "filesystem.write", "deployment.", "financial.", "blockchain.transaction")
# Process-local proof prevents callers from constructing a trusted PolicyDecision
# by setting allowed=True. It is not a sandbox or a boundary against hostile code
# executing inside this Python process.
_DECISION_KEY = secrets.token_bytes(32)


def task_scope_digest(task_id: str, required: frozenset[str], effects: tuple[str, ...]) -> str:
    payload = json.dumps(
        {"task_id": task_id, "required_permissions": sorted(required), "side_effects": list(effects)},
        sort_keys=True, separators=(",", ":"),
    ).encode("utf-8")
    return hashlib.sha256(payload).hexdigest()


def _proof_payload(decision: PolicyDecision) -> bytes:
    payload = {
        "allowed": decision.allowed,
        "requires_approval": decision.requires_approval,
        "reason": decision.reason,
        "missing_permissions": sorted(decision.missing_permissions),
        "policy_version": decision.policy_version,
        "task_id": decision.task_id,
        "scope_digest": decision.scope_digest,
    }
    return json.dumps(payload, sort_keys=True, separators=(",", ":")).encode("utf-8")


def _seal(decision: PolicyDecision) -> PolicyDecision:
    proof = hmac.new(_DECISION_KEY, _proof_payload(decision), hashlib.sha256).hexdigest()
    return PolicyDecision(
        allowed=decision.allowed,
        requires_approval=decision.requires_approval,
        reason=decision.reason,
        missing_permissions=decision.missing_permissions,
        policy_version=decision.policy_version,
        task_id=decision.task_id,
        scope_digest=decision.scope_digest,
        proof=proof,
    )


def verify_decision(
    decision: PolicyDecision, *, task_id: str,
    required_permissions: frozenset[str], side_effects: tuple[str, ...],
) -> bool:
    if decision.task_id != task_id:
        return False
    expected_scope = task_scope_digest(task_id, required_permissions, side_effects)
    if decision.scope_digest != expected_scope or not decision.proof:
        return False
    expected_proof = hmac.new(_DECISION_KEY, _proof_payload(decision), hashlib.sha256).hexdigest()
    return hmac.compare_digest(decision.proof, expected_proof)


class PolicyEngine:
    def evaluate(
        self,
        *,
        task_id: str,
        required_permissions: Iterable[str],
        granted_permissions: Iterable[str],
        side_effects: Iterable[str] = (),
    ) -> PolicyDecision:
        required = frozenset(required_permissions)
        granted = frozenset(granted_permissions)
        effects = tuple(side_effects)
        scope = task_scope_digest(task_id, required, effects)
        missing = required - granted
        if missing:
            return _seal(PolicyDecision(
                allowed=False,
                requires_approval=False,
                reason="Required permissions have not been granted",
                missing_permissions=missing,
                task_id=task_id,
                scope_digest=scope,
            ))

        approval_required = bool(effects) or any(
            permission.startswith(_APPROVAL_PREFIXES) for permission in required
        )
        if approval_required:
            return _seal(PolicyDecision(
                allowed=False,
                requires_approval=True,
                reason="The operation requires explicit approval",
                task_id=task_id,
                scope_digest=scope,
            ))

        return _seal(PolicyDecision(
            allowed=True,
            requires_approval=False,
            reason="All required permissions are granted and policy checks passed",
            task_id=task_id,
            scope_digest=scope,
        ))
