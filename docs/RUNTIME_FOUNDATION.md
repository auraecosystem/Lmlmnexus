# Nexus Runtime Foundation

## Scope

The first executable milestone implements three bounded primitives:

1. **Task engine** — creates project-scoped tasks, validates lifecycle transitions, tracks dependencies, and records structured events.
2. **Capability registry** — registers versioned capability declarations and resolves only capabilities marked enabled and healthy.
3. **Policy engine** — denies tasks with missing permissions and requires explicit approval for declared side effects and sensitive permission classes.

The package targets Python 3.11+ and uses only the Python standard library at runtime.

## Task lifecycle

Supported states:

`proposed → planned → ready → running → verifying → succeeded`

Policy and failure branches include `awaiting_approval`, `blocked`, `failed`, and `cancelled`. Invalid transitions are rejected. A task cannot become ready from `awaiting_approval` without the explicit `TaskEngine.approve(..., approved=True)` path. Dependencies must be successful before dependent work is admitted or started.

## Capability lifecycle

Capability declarations include an identifier, version, domain, input/output schema references, permissions, status, and health. Registration rejects duplicate identifiers and incomplete schema references. Resolution is restricted to enabled, healthy capabilities.

The registry is currently in-memory. It does not load plugins, invoke model adapters, or execute tools.

## Policy behavior

Policy evaluation is fail-closed:

- Any missing required permission denies admission.
- Declared side effects require explicit approval.
- Repository writes, filesystem writes, deployments, financial actions, and blockchain transactions require explicit approval even when their permissions are granted.
- Approval is represented as an explicit decision; the core does not infer approval from user identity or environment state.

This is an initial policy primitive, not a complete identity, authorization, or audit service.

## Events

Task creation and state transitions produce structured events with task ID, event type, actor, outcome, timestamp, and contract version. Events are held in memory and are not durable across process restarts.

## Non-goals and limitations

This milestone does **not** provide:

- LMLM model inference or model loading;
- automatic capability invocation or routing;
- arbitrary code or shell execution;
- durable storage, distributed scheduling, retries, or concurrency control;
- production identity, credential management, or policy administration;
- sandboxing or deployment functionality.

Those capabilities require separate adapters, threat modeling, interfaces, and verification. The task engine must not be treated as an execution sandbox.

## Verification

Run:

```bash
python -m unittest discover -s tests -v
```

GitHub Actions runs the same command with Python 3.11 on pushes to the feature branches and pull requests targeting `main`.
