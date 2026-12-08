"""Ed25519-backed approval verification with explicit issuer trust."""

from __future__ import annotations

import base64
import binascii
import json
import re
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from datetime import timezone
from types import MappingProxyType

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey

from .models import ApprovalGrant

_SIGNATURE_RE = re.compile(r"^[A-Za-z0-9_-]{86}$")
_SCOPE_AUTHORIZER = Callable[[str, str, str], bool]


def approval_signing_payload(grant: ApprovalGrant) -> bytes:
    """Return the canonical UTF-8 payload an approval issuer must sign.

    The signature field is deliberately excluded. All timestamps are normalized
    to UTC with fixed microsecond precision before serialization.
    """
    if grant.issued_at.tzinfo is None or grant.expires_at.tzinfo is None:
        raise ValueError("Approval timestamps must be timezone-aware")
    payload = {
        "contract": "lmlm-nexus-approval-v1",
        "principal_id": grant.principal_id,
        "issuer": grant.issuer,
        "key_id": grant.key_id,
        "task_id": grant.task_id,
        "scope_digest": grant.scope_digest,
        "issued_at": grant.issued_at.astimezone(timezone.utc).isoformat(timespec="microseconds"),
        "expires_at": grant.expires_at.astimezone(timezone.utc).isoformat(timespec="microseconds"),
        "nonce": grant.nonce,
    }
    return json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")


@dataclass(frozen=True, slots=True)
class TrustedIssuer:
    """Locally provisioned Ed25519 public keys and permitted principal IDs.

    Keep multiple key IDs during rotation. Remove a compromised/retired key ID
    from this mapping to revoke it immediately.
    """

    public_keys: Mapping[str, bytes]
    authorized_principals: frozenset[str]

    def __post_init__(self) -> None:
        keys = {key_id: bytes(key) for key_id, key in self.public_keys.items()}
        if not keys or any(not key_id.strip() or len(key) != 32 for key_id, key in keys.items()):
            raise ValueError("Trusted issuer requires key IDs and 32-byte Ed25519 public keys")
        principals = frozenset(item.strip() for item in self.authorized_principals if item.strip())
        if not principals:
            raise ValueError("Trusted issuer requires at least one authorized principal")
        object.__setattr__(self, "public_keys", MappingProxyType(keys))
        object.__setattr__(self, "authorized_principals", principals)


class Ed25519ApprovalVerifier:
    """Verify issuer signatures and task-scope authorization; deny by default.

    The trusted issuer registry must be provisioned through a trusted
    administrative channel. The scope authorizer must consult the deployment's
    authoritative authorization data; it must not trust grant-supplied claims.
    """

    def __init__(
        self,
        trusted_issuers: Mapping[str, TrustedIssuer],
        *,
        authorize_scope: _SCOPE_AUTHORIZER,
    ) -> None:
        issuers = {issuer: trust for issuer, trust in trusted_issuers.items() if issuer.strip()}
        if not issuers or not callable(authorize_scope):
            raise ValueError("Trusted issuers and a scope authorization callback are required")
        self._trusted_issuers = MappingProxyType(issuers)
        self._authorize_scope = authorize_scope

    def verify(self, grant: ApprovalGrant) -> bool:
        trust = self._trusted_issuers.get(grant.issuer)
        if trust is None or grant.principal_id not in trust.authorized_principals:
            return False
        public_key = trust.public_keys.get(grant.key_id)
        if public_key is None:
            return False
        if not all((grant.principal_id, grant.task_id, grant.scope_digest, grant.nonce)):
            return False
        if grant.issued_at.tzinfo is None or grant.expires_at.tzinfo is None:
            return False
        if grant.expires_at <= grant.issued_at:
            return False
        if not _SIGNATURE_RE.fullmatch(grant.signature):
            return False
        try:
            signature = base64.b64decode(
                grant.signature + "==", altchars=b"-_", validate=True
            )
            Ed25519PublicKey.from_public_bytes(public_key).verify(
                signature, approval_signing_payload(grant)
            )
            return bool(self._authorize_scope(
                grant.principal_id, grant.task_id, grant.scope_digest
            ))
        except (InvalidSignature, ValueError, binascii.Error, TypeError):
            return False
        except Exception:
            # Authorization backends must fail closed, including on outages.
            return False
