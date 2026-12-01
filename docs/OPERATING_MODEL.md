# LMLM Nexus Operating Model

## Objective

Provide a repeatable way to move from a user objective to a verified deliverable while keeping decisions, permissions, and evidence visible.

## 1. Execution modes

| Mode | Expected output | Execution behavior |
|---|---|---|
| Discover | Inventory and access report | Read-only |
| Audit | Findings, severity, evidence and recommendations | Read-only unless separately approved |
| Research | Sourced synthesis and open questions | Read-only |
| Architect | Design, interfaces, trade-offs and acceptance criteria | No external writes |
| Plan | Ordered task graph, dependencies and estimates | No external writes |
| Implement | Focused code/config/documentation changes | Isolated branch/workspace |
| Verify | Test/build/security results | Executes only approved checks |
| Release preparation | Release notes, packaging and deployment plan | No production publication |
| Deploy | Deployment result and rollback evidence | Explicit approval required |

## 2. Lifecycle

### Discover
Resolve project identity, repository, branch, available connectors, runtime, user constraints, and source-of-truth documents. Record unavailable access as a blocker rather than guessing.

### Analyze
Separate facts from assumptions. Identify dependencies, risks, impact radius, data sensitivity, and unknowns. Rank findings by severity and confidence.

### Plan
Each task must contain:
- stable task identifier;
- objective and rationale;
- inputs and expected outputs;
- dependencies;
- required capability and permissions;
- acceptance criteria;
- verification procedure;
- rollback or recovery plan where applicable.

### Authorize
Classify the action:
- read-only;
- reversible local change;
- external write;
- destructive or production-impacting action;
- financial or blockchain transaction.

Obtain explicit approval for consequential actions. Approval must identify the target and scope.

### Execute
Run one bounded task at a time where dependencies require it. Capture outputs, errors, environment information, and artifact references. Do not retry unsafe or non-idempotent actions blindly.

### Verify
Use acceptance criteria defined before execution. Prefer automated tests and independent checks. Report skipped tests and environmental blockers explicitly.

### Learn
Persist only useful, project-scoped decisions and facts with source, timestamp, confidence, and retention metadata. Do not convert speculation into permanent project truth.

### Report
The standard report contains:
1. Objective
2. Plan
3. Actions completed
4. Verification and evidence
5. Blockers and risks
6. Deliverables
7. Next recommended action

## 3. Work decomposition

For multi-domain projects, use a parent initiative with independent workstreams. Each workstream owns its files, tests, permissions, and release lifecycle. Cross-workstream dependencies must be explicit interfaces or documented artifacts; avoid implicit repository coupling.

## 4. Failure handling

- Fail closed when permissions, identity, or target scope cannot be verified.
- Stop on unexpected destructive effects or scope expansion.
- Preserve logs and diagnostic evidence without secrets.
- Retry only when the operation is known to be safe or idempotent.
- Escalate unresolved failures with the exact error and next diagnostic step.
- Do not mark a task complete because a command was issued; completion requires observed success and verification.

## 5. Completion criteria

A work item is complete when the deliverable exists, acceptance criteria are checked, relevant tests are run or explicitly marked unavailable, security implications are reviewed, and the result is reported accurately.
