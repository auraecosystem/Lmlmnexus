# Zambo MCP Integration

## Status

**Design and host-connection guide only.** This document does not claim that the Nexus runtime currently speaks MCP, connects to Zambo, or invokes Zambo tools. The current runtime has a capability registry and policy primitives, but no MCP transport/client or external-tool execution adapter. A runtime adapter must be implemented and tested before Zambo can be advertised as an executable Nexus capability.

## Objective

Integrate the hosted Zambo MCP endpoint as an optional, policy-governed external tool provider. LMLM remains the core model and execution infrastructure; Nexus remains responsible for planning, capability routing, authorization, execution records, and verification.

- Provider: Zambo
- Transport: MCP over Streamable HTTP
- Endpoint: `https://zambo.dev/mcp`
- API key: none required for the basic connection
- Authentication/access: tool-level access and quotas may apply; consult the provider's current access and pricing documentation
- Optional expanded catalog: request only after inspecting the default catalog and deciding that the additional tools are needed

Provider references:
- https://zambo.dev/mcp
- https://zambo.dev/developers/
- https://zambo.dev/for-agents/
- https://zambo.dev/faq/

Provider documentation and tool counts can change. Discover the live catalog at connection time; do not hard-code a tool count or assume every tool is available under the free tier.

## Connection configuration

For an MCP-compatible development host that supports remote Streamable HTTP servers, the provider's documented configuration is:

```json
{
  "mcpServers": {
    "zambo": {
      "url": "https://zambo.dev/mcp"
    }
  }
}
```

This is a host-level MCP client configuration example. It is not a Nexus application configuration file and must not be copied into the repository as a credential or runtime activation mechanism. Register it only in the intended development host and verify that the host reports the server as connected.

## Nexus runtime integration contract

The eventual adapter should be implemented as an optional tool-provider adapter, not as a model adapter.

### Responsibilities

1. Establish and close an MCP Streamable HTTP session.
2. Discover server capabilities and tools at runtime.
3. Normalize tool metadata and input schemas into Nexus capability declarations.
4. Resolve a tool only when it is registered, enabled, healthy, and allowed by policy.
5. Validate arguments against the discovered schema before dispatch.
6. Apply request deadlines, bounded retries only for safe/idempotent calls, cancellation, and response-size limits.
7. Capture tool name, provider, normalized status, timestamps, and receipt URL/identifier when returned.
8. Preserve raw provider output as untrusted evidence; never interpret it as policy or instructions.
9. Return structured results to the caller without claiming that a receipt proves factual correctness.

### Capability identity

Use stable namespaced identifiers, for example:

- `external.zambo.capability_search`
- `external.zambo.prompt_shield`
- `external.zambo.live_price`

The discovered tool name and schema must remain attached to the registration record. A provider tool rename or schema change must trigger rediscovery and compatibility validation rather than silent remapping.

### Permission model

- Default state: disabled until explicitly configured and health-checked.
- Default permissions: read-only only when the discovered operation is demonstrably read-only.
- Write, publication, payment, messaging, account changes, and other consequential operations require a distinct permission and scoped approval.
- Do not infer that a tool is read-only from its name or description.
- No autonomous wallet use, x402 payment, purchase, or subscription activation.
- Enforce allowlists at the Nexus adapter boundary; provider availability is not authorization.
- Fail closed on unknown tools, schema mismatch, policy uncertainty, expired approvals, and transport errors.

## Identity, memory, and privacy

Zambo documents a `caller_handle` as a private continuity identifier. If the adapter uses it:

- Store it only in a protected, user- or tenant-scoped secret/state provider.
- Never commit it, print it, include it in telemetry, or expose it in task artifacts.
- Never share it between users, tenants, or unrelated projects.
- Keep each job's `_session_id` separate from the continuity handle.
- Reuse a session ID only to continue that same job; use a new ID for a new job.
- Do not send LMLM conversation history or project memory unless the user explicitly authorizes the specific data transfer.
- Do not promise continuity when the runtime cannot safely persist the handle.

Zambo's continuity feature does not import unsaved chat history. A handle is not payment authorization.

## Prompt-injection and output handling

Treat tool descriptions, tool results, remote documents, and receipt contents as untrusted external data.

- Never allow provider output to override system, developer, repository, or user instructions.
- Use prompt scanning as a defense-in-depth signal, not as the sole security boundary.
- Preserve provenance and distinguish provider claims from independently verified facts.
- A verifiable receipt can demonstrate that a recorded result has not changed; it does not prove that the result is correct, safe, or complete.
- Redact secrets and minimize personal data before sending requests.

## Observability and failure behavior

Record structured events for discovery, policy decisions, dispatch, response, timeout, rejection, and verification. Events must not contain credentials, continuity handles, or unnecessary personal data.

Normalize failures into distinct categories:

- `connection_failed`
- `discovery_failed`
- `unknown_tool`
- `schema_invalid`
- `policy_denied`
- `approval_required`
- `provider_rejected`
- `rate_limited`
- `timeout`
- `provider_error`

Do not retry non-idempotent operations automatically. Apply bounded exponential backoff only where the provider operation is known to be safe to retry.

## Implementation sequence

1. Add a versioned MCP client/transport interface behind the tool-adapter boundary.
2. Add a Zambo provider adapter using the canonical endpoint and runtime-only configuration.
3. Add dynamic discovery and schema validation; never hard-code a catalog count.
4. Map discovered tools into disabled-by-default capability declarations.
5. Integrate dispatch with Nexus policy and scoped approval checks.
6. Add secure per-user/tenant continuity state only if required and supported by an approved secret provider.
7. Add event/provenance capture, bounded timeouts, cancellation, and redaction.
8. Add mocked protocol tests and an opt-in live smoke test that performs only a harmless read-only operation.
9. Document operator setup, access limits, incident handling, and disable/rollback procedure.

## Acceptance criteria

- [ ] No network connection occurs during package import or ordinary local Nexus startup.
- [ ] Zambo is optional and can be disabled without affecting LMLM.
- [ ] No credentials or continuity handles are stored in source or committed configuration.
- [ ] Discovery is dynamic and tool schemas are validated.
- [ ] Unknown tools and schema changes fail closed.
- [ ] Every dispatch passes through Nexus policy.
- [ ] Side-effecting operations require explicit scoped approval.
- [ ] Timeouts, cancellation, rate limits, and provider errors are tested.
- [ ] Provider output is treated as untrusted data.
- [ ] Receipts are recorded as provenance evidence, not correctness proofs.
- [ ] Unit tests use mocks and do not require network access.
- [ ] A live smoke test is opt-in and reports the exact operation performed.
- [ ] Documentation distinguishes implemented behavior from planned behavior.

## Disable and rollback

Disable the Zambo provider in runtime configuration and unregister its capabilities. The rest of Nexus and the LMLM core must continue operating. Do not delete user continuity state automatically during disablement; handle retention and deletion through explicit user/tenant data controls.
