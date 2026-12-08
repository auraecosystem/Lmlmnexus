from __future__ import annotations

import unittest
from dataclasses import replace
from datetime import timedelta

from nexus_core.models import ApprovalGrant, utc_now
from nexus_core.policy import task_scope_digest

from nexus_core import (
    Capability,
    CapabilityError,
    CapabilityRegistry,
    CapabilityStatus,
    PolicyEngine,
    TaskEngine,
    TaskError,
    TaskStatus,
)


class CapabilityRegistryTests(unittest.TestCase):
    def test_register_and_resolve_enabled_healthy_capability(self) -> None:
        registry = CapabilityRegistry()
        capability = Capability(
            id="software.repository_audit",
            version="1.0.0",
            domain="software_engineering",
            input_schema="schemas/audit-input.json",
            output_schema="schemas/audit-output.json",
            status=CapabilityStatus.ENABLED,
            healthy=True,
        )
        registry.register(capability)
        self.assertEqual(registry.resolve(capability.id), capability)

    def test_duplicate_registration_is_rejected(self) -> None:
        registry = CapabilityRegistry()
        capability = Capability("x", "1", "test", "in", "out")
        registry.register(capability)
        with self.assertRaises(CapabilityError):
            registry.register(capability)

    def test_unhealthy_or_disabled_capability_cannot_be_resolved(self) -> None:
        registry = CapabilityRegistry()
        capability = Capability("x", "1", "test", "in", "out")
        registry.register(capability)
        with self.assertRaises(CapabilityError):
            registry.resolve("x")


class PolicyEngineTests(unittest.TestCase):
    def setUp(self) -> None:
        self.policy = PolicyEngine()

    def test_missing_permission_denies(self) -> None:
        decision = self.policy.evaluate(
            task_id="task-1", required_permissions={"repository.read"}, granted_permissions=set()
        )
        self.assertFalse(decision.allowed)
        self.assertEqual(decision.missing_permissions, {"repository.read"})

    def test_side_effect_requires_explicit_approval(self) -> None:
        decision = self.policy.evaluate(
            task_id="task-1",
            required_permissions={"repository.write"},
            granted_permissions={"repository.write"},
            side_effects={"modify_repository"},
        )
        self.assertFalse(decision.allowed)
        self.assertTrue(decision.requires_approval)

    def test_approval_cannot_be_granted_by_policy_evaluation(self) -> None:
        decision = self.policy.evaluate(
            task_id="task-1",
            required_permissions={"repository.write"},
            granted_permissions={"repository.write"},
            side_effects={"modify_repository"},
        )
        self.assertFalse(decision.allowed)
        self.assertTrue(decision.requires_approval)


class AcceptApprovalVerifier:
    def verify(self, grant):
        return grant.signature == "test-signature" and grant.issuer == "test-issuer"


class TaskEngineTests(unittest.TestCase):
    def setUp(self) -> None:
        self.engine = TaskEngine(approval_verifier=AcceptApprovalVerifier())
        self.policy = PolicyEngine()

    def create(self, *, dependencies=()):
        return self.engine.create_task(
            project_id="test-project",
            objective="Implement a bounded task",
            acceptance_criteria=["A testable result exists"],
            dependencies=dependencies,
        )

    def evaluate(self, task):
        return self.policy.evaluate(
            task_id=task.id,
            required_permissions=task.required_permissions,
            granted_permissions=task.required_permissions,
            side_effects=task.side_effects,
        )

    def test_task_lifecycle_and_event_provenance(self) -> None:
        task = self.create()
        self.engine.plan(task.id)
        self.assertEqual(self.engine.admit(task.id, self.evaluate(task)).status, TaskStatus.READY)
        self.engine.transition(task.id, TaskStatus.RUNNING)
        self.engine.transition(task.id, TaskStatus.VERIFYING)
        self.engine.transition(task.id, TaskStatus.SUCCEEDED)
        self.assertEqual(self.engine.get_task(task.id).status, TaskStatus.SUCCEEDED)
        self.assertEqual(len(self.engine.events(task_id=task.id)), 6)

    def test_dependencies_block_readiness_until_success(self) -> None:
        first = self.create()
        second = self.create(dependencies=[first.id])
        self.engine.plan(first.id)
        self.engine.plan(second.id)
        self.assertEqual([item.id for item in self.engine.ready_tasks()], [first.id])
        with self.assertRaises(TaskError):
            self.engine.admit(second.id, self.evaluate(second))
        self.engine.admit(first.id, self.evaluate(first))
        self.engine.transition(first.id, TaskStatus.RUNNING)
        self.engine.transition(first.id, TaskStatus.VERIFYING)
        self.engine.transition(first.id, TaskStatus.SUCCEEDED)
        self.assertEqual([item.id for item in self.engine.ready_tasks()], [second.id])

    def approval_grant(self, task, *, nonce="nonce-1", expires_at=None, signature="test-signature"):
        now = utc_now()
        return ApprovalGrant(
            principal_id="reviewer-123", issuer="test-issuer", task_id=task.id,
            scope_digest=task_scope_digest(task.id, task.required_permissions, task.side_effects),
            issued_at=now - timedelta(seconds=1), expires_at=expires_at or now + timedelta(minutes=5),
            nonce=nonce, signature=signature,
        )

    def test_approval_gate_cannot_be_bypassed(self) -> None:
        task = self.engine.create_task(
            project_id="test-project",
            objective="Modify a repository",
            acceptance_criteria=["Change is reviewed"],
            required_permissions={"repository.write"},
            side_effects=["modify_repository"],
        )
        self.engine.plan(task.id)
        decision = self.evaluate(task)
        self.assertEqual(self.engine.admit(task.id, decision).status, TaskStatus.AWAITING_APPROVAL)
        with self.assertRaises(TaskError):
            self.engine.transition(task.id, TaskStatus.READY)
        with self.assertRaises(TypeError):
            self.engine.transition(task.id, TaskStatus.READY, approval_granted=True)
        self.assertEqual(self.engine.approve(task.id, self.approval_grant(task)).status, TaskStatus.READY)

    def test_approval_requires_configured_verifier(self) -> None:
        engine = TaskEngine()
        task = engine.create_task(project_id="p", objective="write", acceptance_criteria=["review"], required_permissions={"repository.write"}, side_effects=["write"])
        engine.plan(task.id)
        policy = PolicyEngine().evaluate(task_id=task.id, required_permissions=task.required_permissions, granted_permissions=task.required_permissions, side_effects=task.side_effects)
        engine.admit(task.id, policy)
        with self.assertRaisesRegex(TaskError, "No approval verifier"):
            engine.approve(task.id, self.approval_grant(task))

    def test_approval_grant_rejects_invalid_signature_and_expiry(self) -> None:
        task = self.engine.create_task(project_id="p", objective="write", acceptance_criteria=["review"], required_permissions={"repository.write"}, side_effects=["write"])
        self.engine.plan(task.id)
        self.engine.admit(task.id, self.evaluate(task))
        expired = self.approval_grant(task, expires_at=utc_now() - timedelta(seconds=1))
        with self.assertRaisesRegex(TaskError, "expired"):
            self.engine.approve(task.id, expired)
        invalid = self.approval_grant(task, nonce="nonce-2", signature="bad")
        with self.assertRaisesRegex(TaskError, "invalid"):
            self.engine.approve(task.id, invalid)

    def test_approval_event_records_nonce_and_rejects_replay(self) -> None:
        task = self.engine.create_task(project_id="p", objective="write", acceptance_criteria=["review"], required_permissions={"repository.write"}, side_effects=["write"])
        self.engine.plan(task.id)
        self.engine.admit(task.id, self.evaluate(task))
        grant = self.approval_grant(task)
        self.engine.approve(task.id, grant)
        event = self.engine.events(task_id=task.id)[-1]
        self.assertIn("approval_nonce:nonce-1", event.evidence)
        self.engine.transition(task.id, TaskStatus.BLOCKED)
        self.engine.transition(task.id, TaskStatus.PLANNED)
        self.engine.admit(task.id, self.evaluate(task))
        with self.assertRaisesRegex(TaskError, "nonce has already been used"):
            self.engine.approve(task.id, grant)

    def test_forged_policy_decision_is_rejected(self) -> None:
        task = self.create()
        self.engine.plan(task.id)
        forged = replace(
            self.evaluate(task), allowed=True, requires_approval=False, proof="not-a-valid-proof"
        )
        with self.assertRaisesRegex(TaskError, "untrusted"):
            self.engine.admit(task.id, forged)

    def test_policy_decision_cannot_be_reused_for_another_task(self) -> None:
        first = self.create()
        second = self.create()
        self.engine.plan(first.id)
        self.engine.plan(second.id)
        with self.assertRaisesRegex(TaskError, "another task"):
            self.engine.admit(second.id, self.evaluate(first))

    def test_task_revision_increments_on_each_transition(self) -> None:
        task = self.create()
        planned = self.engine.plan(task.id)
        self.assertEqual(planned.revision, task.revision + 1)
        ready = self.engine.admit(task.id, self.evaluate(task))
        self.assertEqual(ready.revision, planned.revision + 1)

    def test_invalid_transition_is_rejected(self) -> None:
        task = self.create()
        with self.assertRaises(TaskError):
            self.engine.transition(task.id, TaskStatus.SUCCEEDED)

    def test_unknown_dependency_is_rejected(self) -> None:
        with self.assertRaises(TaskError):
            self.create(dependencies=["missing-task"])

    def test_acceptance_criteria_are_required(self) -> None:
        with self.assertRaises(TaskError):
            self.engine.create_task(project_id="test-project", objective="No criteria", acceptance_criteria=[])


if __name__ == "__main__":
    unittest.main()
