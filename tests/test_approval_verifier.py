from __future__ import annotations

import base64
import unittest
from dataclasses import replace
from datetime import timedelta

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from nexus_core import (
    ApprovalGrant,
    Ed25519ApprovalVerifier,
    PolicyEngine,
    TaskEngine,
    TaskStatus,
    TrustedIssuer,
    approval_signing_payload,
)
from nexus_core.models import utc_now
from nexus_core.policy import task_scope_digest


class Ed25519ApprovalVerifierTests(unittest.TestCase):
    def setUp(self) -> None:
        self.private_key = Ed25519PrivateKey.from_private_bytes(bytes(range(32)))
        self.public_key = self.private_key.public_key().public_bytes(
            encoding=serialization.Encoding.Raw,
            format=serialization.PublicFormat.Raw,
        )
        self.trust = TrustedIssuer(
            public_keys={"issuer-key-2026-a": self.public_key},
            authorized_principals=frozenset({"reviewer-1"}),
        )
        self.authorized_scopes: set[tuple[str, str, str]] = set()
        self.verifier = Ed25519ApprovalVerifier(
            {"https://issuer.example": self.trust},
            authorize_scope=lambda principal, task, scope: (
                principal, task, scope
            ) in self.authorized_scopes,
        )

    def make_grant(self, **overrides) -> ApprovalGrant:
        now = utc_now()
        values = {
            "principal_id": "reviewer-1",
            "issuer": "https://issuer.example",
            "task_id": "task-123",
            "scope_digest": "a" * 64,
            "issued_at": now - timedelta(seconds=2),
            "expires_at": now + timedelta(minutes=5),
            "nonce": "nonce-unique-1",
            "signature": "",
            "key_id": "issuer-key-2026-a",
        }
        signature_override = overrides.pop("signature", None)
        values.update(overrides)
        unsigned = ApprovalGrant(**values)
        if signature_override is not None:
            return replace(unsigned, signature=signature_override)
        signature = base64.urlsafe_b64encode(
            self.private_key.sign(approval_signing_payload(unsigned))
        ).decode("ascii").rstrip("=")
        return replace(unsigned, signature=signature)

    def authorize(self, grant: ApprovalGrant) -> None:
        self.authorized_scopes.add(
            (grant.principal_id, grant.task_id, grant.scope_digest)
        )

    def test_valid_ed25519_signature_and_authorized_scope(self) -> None:
        grant = self.make_grant()
        self.authorize(grant)
        self.assertTrue(self.verifier.verify(grant))

    def test_tampered_signed_claim_is_rejected(self) -> None:
        grant = self.make_grant()
        self.authorize(grant)
        self.assertFalse(self.verifier.verify(replace(grant, task_id="other-task")))

    def test_cryptographically_invalid_signature_is_rejected(self) -> None:
        grant = self.make_grant()
        self.authorize(grant)
        replacement = "A" if grant.signature[0] != "A" else "B"
        tampered = replace(grant, signature=replacement + grant.signature[1:])
        self.assertFalse(self.verifier.verify(tampered))

    def test_unknown_issuer_and_key_id_are_rejected(self) -> None:
        grant = self.make_grant()
        self.authorize(grant)
        self.assertFalse(self.verifier.verify(replace(grant, issuer="https://unknown.example")))
        self.assertFalse(self.verifier.verify(replace(grant, key_id="retired-key")))

    def test_principal_not_allowlisted_is_rejected(self) -> None:
        grant = self.make_grant(principal_id="untrusted-user")
        self.authorize(grant)
        self.assertFalse(self.verifier.verify(grant))

    def test_scope_authorization_denial_and_backend_failure_fail_closed(self) -> None:
        grant = self.make_grant()
        self.assertFalse(self.verifier.verify(grant))
        broken = Ed25519ApprovalVerifier(
            {"https://issuer.example": self.trust},
            authorize_scope=lambda *_: (_ for _ in ()).throw(RuntimeError("authorization unavailable")),
        )
        self.assertFalse(broken.verify(grant))

    def test_malformed_signature_and_naive_timestamps_are_rejected(self) -> None:
        grant = self.make_grant(signature="not-a-signature")
        self.assertFalse(self.verifier.verify(grant))
        valid = self.make_grant()
        naive = replace(valid, issued_at=valid.issued_at.replace(tzinfo=None))
        self.assertFalse(self.verifier.verify(naive))

    def test_key_rotation_supports_overlapping_key_ids_and_revocation(self) -> None:
        second_private = Ed25519PrivateKey.from_private_bytes(bytes(reversed(range(32))))
        second_public = second_private.public_key().public_bytes(
            encoding=serialization.Encoding.Raw,
            format=serialization.PublicFormat.Raw,
        )
        rotated_trust = TrustedIssuer(
            public_keys={
                "issuer-key-2026-a": self.public_key,
                "issuer-key-2026-b": second_public,
            },
            authorized_principals=frozenset({"reviewer-1"}),
        )
        rotated_verifier = Ed25519ApprovalVerifier(
            {"https://issuer.example": rotated_trust},
            authorize_scope=lambda *_: True,
        )
        grant = self.make_grant(key_id="issuer-key-2026-b", signature="")
        signature = base64.urlsafe_b64encode(
            second_private.sign(approval_signing_payload(grant))
        ).decode("ascii").rstrip("=")
        grant = replace(grant, signature=signature)
        self.assertTrue(rotated_verifier.verify(grant))

        revoked_verifier = Ed25519ApprovalVerifier(
            {
                "https://issuer.example": TrustedIssuer(
                    public_keys={"issuer-key-2026-b": second_public},
                    authorized_principals=frozenset({"reviewer-1"}),
                )
            },
            authorize_scope=lambda *_: True,
        )
        old_key_grant = self.make_grant()
        self.assertFalse(revoked_verifier.verify(old_key_grant))

    def test_task_engine_accepts_only_cryptographically_verified_grant(self) -> None:
        task_engine = TaskEngine(approval_verifier=self.verifier)
        task = task_engine.create_task(
            project_id="security-test",
            objective="Perform privileged operation",
            acceptance_criteria=["Approval is cryptographically verified"],
            required_permissions={"repository.write"},
            side_effects=["modify_repository"],
        )
        task_engine.plan(task.id)
        decision = PolicyEngine().evaluate(
            task_id=task.id,
            required_permissions=task.required_permissions,
            granted_permissions=task.required_permissions,
            side_effects=task.side_effects,
        )
        task_engine.admit(task.id, decision)
        grant = self.make_grant(
            task_id=task.id,
            scope_digest=task_scope_digest(
                task.id, task.required_permissions, task.side_effects
            ),
        )
        self.authorize(grant)
        self.assertEqual(task_engine.approve(task.id, grant).status, TaskStatus.READY)


if __name__ == "__main__":
    unittest.main()
