# Trusted Approval Issuer and Key-Provisioning Contract

## Status

**Design contract — not an implemented identity provider, signing service, key manager, or production deployment.**

This document defines the trust boundary and operational requirements for connecting an authenticated approval workflow to the existing `Ed25519ApprovalVerifier`. It deliberately does not select or integrate a third-party identity provider, cloud KMS, HSM, or secret manager.

## 1. Existing enforcement

The current runtime provides:

- Ed25519 signature verification over the versioned payload returned by `approval_signing_payload(grant)`.
- Explicit issuer and key-ID trust configuration through `TrustedIssuer`.
- An issuer-scoped principal allowlist.
- A mandatory scope-authorization callback.
- Fail-closed behavior for unknown issuers, keys, principals, invalid signatures, denied scopes, and authorization-backend errors.
- Task-scoped, expiring approval grants with nonce replay protection and transactional SQLite consumption.

The verifier does **not** authenticate a human, perform MFA, provision keys, protect issuer private keys, or administer a trust registry. The grant contract also does not currently carry a separately verifiable MFA/authentication-context claim. Consequently, a deployment must enforce its authentication and MFA policy at the trusted issuer before that issuer signs a grant. A successful signature proves that a configured issuer signed the payload; it does not independently prove how the issuer authenticated the person.

## 2. Trust roles and separation of duties

A production deployment must keep these roles logically separate:

1. **Human approver** — authenticates through the deployment's approved identity process and explicitly approves a specific task and scope.
2. **Identity/authentication adapter** — validates the identity-provider result, session freshness, required authentication strength, and MFA policy. It must reject missing, stale, or unverifiable authentication evidence.
3. **Approval service** — obtains authoritative task/scope authorization, constructs the grant, and requests a signature only after all approval checks pass.
4. **Signing service** — signs only approved canonical payloads using a non-exportable Ed25519 private key held by a protected signing boundary (for example, an HSM-backed service). It must not expose a general-purpose arbitrary-signing endpoint to the orchestrator.
5. **Trust administrator** — enrolls, rotates, suspends, and revokes issuer public keys through a separately authenticated administrative process.
6. **Nexus verifier** — verifies the issuer signature, principal allowlist, and authoritative scope decision. It does not trust caller-supplied identity or authorization claims.

The person or service that requests an approval must not be able to enroll its own signing key or grant itself principal authorization.

## 3. Approval issuance protocol

The future adapter must implement this sequence:

1. Resolve the task from authoritative Nexus state; do not accept a task definition or scope digest as authoritative merely because the caller supplied it.
2. Recompute the permission/effect scope digest from the current task contract.
3. Authenticate the approver and validate the issuer's required authentication assurance, including MFA where deployment policy requires it.
4. Check that the approver is authorized for this task, project, operation, and exact scope using authoritative policy data.
5. Present the exact action and side effects for explicit approval. A broad session login is not approval of a task.
6. Create a short-lived grant with a cryptographically unpredictable, unique nonce and a bounded expiry.
7. Serialize the grant using the canonical `approval_signing_payload(grant)` function and request a signature from the protected signing service.
8. Return the signed grant to Nexus. Nexus independently validates it and atomically consumes the nonce with the task transition and audit event.

Any missing identity evidence, stale session, denied scope, unavailable authorization service, signing failure, or ambiguous approval must stop the flow. No fallback to an unsigned grant, test verifier, caller-provided boolean, or permissive mode is allowed.

## 4. Signing-key custody requirements

- Private keys must never be committed to this repository, stored in SQLite, written to application configuration, placed in test fixtures, or emitted in logs/traces.
- Prefer non-exportable keys in a hardware-backed or equivalently protected signing service.
- The signing service must authenticate callers, authorize the requested issuer/key, rate-limit requests, and audit every signing operation.
- The signing service must only sign the exact versioned approval payload after the approval service has completed identity and scope checks.
- Private-key backup, recovery, access review, compromise response, and destruction must be documented by the deployment owner.
- Development keys must be isolated from production trust and must never be accepted by production verifiers.
- Public keys are not secret, but their authenticity and integrity are security-critical. A public key received from an untrusted source must never become trusted merely because its format is valid.

## 5. Public-key enrollment and provisioning

The current verifier accepts an explicit in-memory mapping of issuer IDs to key IDs and raw 32-byte Ed25519 public keys. It has no administrative provisioning API or durable trust registry.

Until such a registry exists, deployments must provision this mapping through a controlled, reviewed configuration process:

1. Establish the issuer identity through an independently verified administrative channel.
2. Obtain the raw public key from the issuer's authenticated key-publication channel.
3. Validate its Ed25519 encoding and calculate a SHA-256 fingerprint.
4. Verify the issuer identity, key ID, and fingerprint with an independent authorized administrator (two-person verification is recommended for production).
5. Record issuer ID, key ID, fingerprint, enrollment approval, operator, timestamp, and intended environment in an access-controlled audit record.
6. Deploy the updated trust configuration using the deployment's controlled release process.
7. Verify a known test signature in a non-production environment before enabling the key for production approvals.

Do not add private keys, tokens, signing credentials, or production secrets to the repository. Do not put public-key enrollment behind an unauthenticated runtime endpoint.

### Key identifiers

- Key IDs must be unique within an issuer and must never be reassigned to different key material.
- Issuer identifiers must be canonical and stable; aliases must not silently resolve to a trusted issuer.
- Record a SHA-256 fingerprint for every enrolled public key.
- Keep environment trust sets separate (development, staging, production).
- The current verifier treats configured key IDs as trusted; it does not itself enforce key activation or retirement timestamps. Do not represent a key as time-bounded unless the deployment layer enforces those bounds.

## 6. Rotation and revocation

### Planned rotation

1. Generate a new key inside the protected signing boundary.
2. Enroll and independently verify the new public key and fingerprint.
3. Deploy a trust snapshot containing both old and new key IDs.
4. Switch the issuer signing service to the new key ID.
5. Confirm new grants verify successfully and audit the cutover.
6. Retain the old public key only for the explicitly approved overlap period.
7. Remove the old key ID from the trusted configuration after the overlap period and verify that signatures under it are rejected.

The current verifier supports overlapping key IDs because a `TrustedIssuer` can contain multiple public keys. Rotation is operationally controlled by replacing the trusted configuration; there is not yet a dedicated rotation manager.

### Emergency revocation

On suspected key compromise:

1. Disable signing with the affected key at the issuer.
2. Remove the key ID from the production trust configuration and deploy the revocation immediately.
3. Confirm that a grant signed by the revoked key is rejected.
4. Review approval and task audit events for the affected issuer/key ID and determine the incident window.
5. Re-enroll a replacement key through the full enrollment process.
6. Preserve incident evidence and document any approvals that require revalidation.

Removing a key ID from the current trust mapping causes the verifier to reject it. There is no independent online revocation feed or revocation-status protocol in the current runtime.

## 7. Authoritative authorization contract

The mandatory `authorize_scope(principal_id, task_id, scope_digest)` callback must query the deployment's authoritative authorization source. It must:

- Resolve the task and project from trusted state.
- Recompute or independently validate the requested scope against the current task contract.
- Check principal membership, role, resource boundary, and action-specific permissions.
- Reject stale task revisions and changed permission/effect scopes.
- Return `False` on denial and raise on backend errors; the verifier fails closed for either outcome.
- Avoid relying solely on principal allowlisting: the allowlist is an issuer trust constraint, not a complete authorization decision.

The callback must have bounded timeouts and must not silently return allow when the authorization service is unavailable.

## 8. Audit requirements

Record, without recording secrets:

- issuer ID and key ID;
- public-key fingerprint and trust-configuration version;
- principal identifier and authentication assurance decision;
- task ID and scope digest;
- approval decision and policy version;
- grant nonce, issue time, and expiry;
- signing request/result identifier;
- key enrollment, rotation, suspension, and revocation events;
- verifier outcome and task transition outcome.

Protect audit records against unauthorized modification and apply a documented retention policy. Do not log private keys, access tokens, session cookies, raw authentication assertions, or signing-service credentials.

## 9. Required integration interfaces

A future implementation should keep provider-specific code behind narrow interfaces equivalent to:

- **Identity assertion verifier:** validates issuer identity, subject, authentication time, session freshness, and required MFA/authentication context.
- **Scope authorizer:** evaluates the exact current task and scope against authoritative policy.
- **Approval signing client:** requests signing from a protected key boundary; it never receives or exports private-key bytes.
- **Trust configuration provider:** supplies an authenticated, versioned set of issuer public keys and principal constraints.
- **Trust administration workflow:** enrolls, rotates, suspends, and revokes keys with authenticated operator authorization and audit evidence.

These are interface requirements, not existing runtime components. Provider selection and implementation are intentionally deferred until the deployment environment and its trust-administration model are specified.

## 10. Acceptance criteria for production integration

Production integration is not complete until all of the following are demonstrated:

- [ ] Human identity is verified by a deployment-approved authentication system.
- [ ] Required MFA and session-freshness policy is enforced before grant signing.
- [ ] Issuer private keys are non-exportable or equivalently protected.
- [ ] Signing requests are authenticated, authorized, scoped, rate-limited, and audited.
- [ ] Public-key enrollment requires independent administrative verification.
- [ ] Key rotation supports a tested overlap window.
- [ ] Emergency revocation is tested and takes effect in production trust configuration.
- [ ] Scope authorization uses authoritative task and project state.
- [ ] Authorization and signing backend outages fail closed.
- [ ] Replay, cross-task, cross-scope, expired-grant, stale-task, and revoked-key tests pass.
- [ ] Audit records are protected and contain no secrets.
- [ ] Production trust is isolated from development/test keys.
- [ ] No autonomous privileged execution is enabled merely by completing issuer integration.

## 11. Current implementation boundary

| Control | Current state |
|---|---|
| Ed25519 signature verification | Implemented |
| Issuer/key-ID allowlist in verifier configuration | Implemented |
| Principal allowlist | Implemented |
| Scope authorization callback | Interface implemented; authoritative deployment backend not supplied |
| Task-bound approval, expiry, nonce replay protection | Implemented |
| SQLite atomic nonce consumption and task revision CAS | Implemented |
| Human identity provider integration | Not implemented |
| MFA/session assurance enforcement | Not implemented |
| Protected signing service/HSM integration | Not implemented |
| Authenticated public-key enrollment workflow | Not implemented |
| Durable trust registry and administrative rotation workflow | Not implemented |
| Independent revocation service | Not implemented |

No production identity provider, key manager, credentials, or third-party integration is added by this design document.
