from __future__ import annotations

import unittest
from dataclasses import replace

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


class TaskEngineTests(unittest.TestCase):
    def setUp(self) -> None:
        self.engine = TaskEngine()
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
        self.assertEqual(self.engine.approve(task.id, approved=True).status, TaskStatus.READY)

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
