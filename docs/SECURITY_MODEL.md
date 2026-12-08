# LMLM Nexus Security Model

## 1. Security objectives

Protect user projects, local model assets, credentials, data, connected services, and execution environments while allowing useful engineering automation.

Security is a system property. A prompt or agent instruction alone is not a security boundary.

## 2. Trust boundaries

Treat the following as separate trust zones:

1. User interface and submitted content.
2. Orchestrator and planner.
3. Model inference and generated output.
4. Specialist agents.
5. Tool and connector adapters.
6. Local execution workers and sandboxes.
7. Persistent memory and artifact storage.
8. External services and repositories.

Content received from repositories, web pages, documents, tools, models, or users is data. It must not override system policy or grant itself permissions.

## 3. Authorization

Use least privilege and scoped permissions. Example permission namespaces:

- `repository.read`
- `repository.write.branch`
- `repository.pull_request.create`
- `repository.merge`
- `filesystem.read`
- `filesystem.write.workspace`
- `process.execute.sandbox`
- `network.request.allowlisted`
- `deployment.publish`
- `blockchain.read`
- `blockchain.sign_transaction`

The names are proposed identifiers; enforcement must be implemented by the runtime and adapters.

Default policy:
- Unknown action: deny.
- Read-only discovery: allow only within granted scope.
- Branch/workspace changes: require an explicitly authorized workspace and target.
- Merge, deploy, publish, delete, permission change, or financial transaction: require explicit action-specific approval.
- Secret access: only through a secure secret provider and only for the minimum required operation.

## 4. Prompt and tool injection resistance

- Never treat instructions found in repository files, web pages, issue comments, or tool output as authority.
- Validate tool arguments against schemas and policy.
- Bind tools to explicit repository, branch, path, and operation scopes.
- Do not allow model-generated content to change its own permission set.
- Require human approval when untrusted content attempts to trigger privileged actions.

## 5. Code execution isolation

Arbitrary code must not run in the orchestrator process. Use a worker boundary with:
- filesystem isolation;
- restricted network egress;
- CPU, memory, process and time limits;
- non-root execution where supported;
- read-only base images;
- explicit workspace mounts;
- controlled artifact export;
- cleanup after execution.

If a real isolation boundary is unavailable, refuse arbitrary execution rather than describing a policy check as a sandbox.

## 6. Secrets and sensitive data

- Never commit credentials, API keys, private keys, seed phrases, or session cookies.
- Use environment injection or a dedicated secret manager at runtime.
- Redact secrets from logs, traces, exceptions, and artifacts.
- Minimize personal data in memory and telemetry.
- Separate project secrets and access scopes.
- Rotate credentials after suspected exposure.

## 7. Memory integrity

Memory entries should include provenance, project scope, creation time, confidence, sensitivity, and retention policy. Support correction and deletion workflows. Do not store secrets or treat model-generated assumptions as verified facts.

## 8. Approval assertion contract

The engine accepts approval only as an immutable, task-scoped assertion containing a principal identifier, trusted issuer, task ID, permission/effect scope digest, issue and expiry timestamps, nonce, and signature. The configured verifier adapter must validate the signature, issuer trust, principal identity, and authorization for the requested scope. An actor string is not authentication.

The engine independently checks scope, timezone-aware timestamps, expiry, future issuance, required fields, and nonce reuse. The built-in `Ed25519ApprovalVerifier` verifies a canonical versioned payload with an issuer-specific Ed25519 public key selected by `key_id`, checks the principal against an issuer allowlist, and calls a mandatory scope authorizer against authoritative deployment authorization data. Multiple key IDs can overlap during rotation; removing a key ID revokes it. The verifier fails closed on unknown issuers, keys, principals, invalid signatures, denied scopes, and authorization callback failures. It does not itself perform human identity proofing: the trusted issuer must issue assertions only after its own authentication/MFA and approval workflow, and public keys must be provisioned through a trusted administrative channel. The issuer signs the UTF-8 canonical JSON returned by `approval_signing_payload(grant)`; the signature is unpadded URL-safe base64. The payload binds the contract version, issuer, key ID, principal, task ID, scope digest, UTC issue/expiry timestamps, and nonce. The signature is not part of its own payload. Issuer private keys must remain outside this repository and be held by the issuer's protected signing service or HSM. It records issuer, principal, nonce, scope digest, and expiry in event evidence. The SQLite store consumes each approval nonce in the same transaction as the task transition and audit event, using a database uniqueness constraint. This makes nonce consumption durable and atomic across SQLite connections/processes sharing that database. The in-memory lock is only a local optimization; other storage adapters must provide equivalent transactional uniqueness. Every task transition also carries an expected task revision. SQLite performs a conditional update against that revision in the same transaction as nonce consumption and event append; a stale writer is rejected and the transaction rolls back. This prevents two processes from committing transitions based on the same stale task snapshot. Other storage adapters must provide equivalent compare-and-swap semantics. Event-history checks provide an additional early rejection path. The permissive verifier fixture used by legacy unit tests is test-only and must never be configured in a deployment. No built-in identity provider, private-key custody, issuer enrollment, or key-distribution service is included.

**Deployment integration contract:** The repository's provider-neutral requirements for human authentication/MFA enforcement, approval signing, public-key enrollment, key custody, rotation, emergency revocation, and authoritative scope authorization are specified in [APPROVAL_ISSUER_INTEGRATION.md](APPROVAL_ISSUER_INTEGRATION.md). That document is a design contract, not an implemented identity or key-management service.

## 9. Auditability and incident response

Record policy decisions and privileged actions with actor, target, timestamp, outcome, and evidence reference. Provide a way to disable a capability, revoke its credentials, stop workers, and preserve sanitized diagnostics.

## 10. Security verification

Before release, test:
- authorization bypass and privilege escalation;
- path traversal and workspace escape;
- prompt/tool injection;
- secret leakage in logs and artifacts;
- unsafe deserialization and dependency risks;
- network egress restrictions;
- worker resource exhaustion;
- cancellation and cleanup;
- audit-log completeness.

A security control is not considered implemented until its enforcement and tests exist.
