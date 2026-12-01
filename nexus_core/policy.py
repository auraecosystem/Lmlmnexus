"""Fail-closed permission evaluation for task admission."""

from __future__ import annotations

from collections.abc import Iterable

from .models import PolicyDecision

_APPROVAL_PREFIXES = ("repository.write", "filesystem.write", "deployment.", "financial.", "blockchain.transaction")


class PolicyEngine:
    def evaluate(
        self,
        *,
        required_permissions: Iterable[str],
        granted_permissions: Iterable[str],
        side_effects: Iterable[str] = (),
        approval_granted: bool = False,
    ) -> PolicyDecision:
        required = frozenset(required_permissions)
        granted = frozenset(granted_permissions)
        effects = tuple(side_effects)
        missing = required - granted
        if missing:
            return PolicyDecision(
                allowed=False,
                requires_approval=False,
                reason="Required permissions have not been granted",
                missing_permissions=missing,
            )

        approval_required = bool(effects) or any(
            permission.startswith(_APPROVAL_PREFIXES) for permission in required
        )
        if approval_required and not approval_granted:
            return PolicyDecision(
                allowed=False,
                requires_approval=True,
                reason="The operation requires explicit approval",
            )

        return PolicyDecision(
            allowed=True,
            requires_approval=False,
            reason="All required permissions are granted and policy checks passed",
        )
