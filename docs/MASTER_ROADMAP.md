# LMLM Nexus Master Roadmap

This roadmap describes implementation stages for the architecture in this repository. A phase is complete only when its acceptance criteria are demonstrated by code, tests, and review.

## Phase 0 — Repository foundation

**Deliverables**
- Project overview and repository agent instructions.
- Architecture, operating model, security model, and roadmap.
- Contribution conventions and status vocabulary.

**Acceptance**
- Documentation is internally consistent.
- Every planned capability is labeled as planned until implemented.
- Documentation links resolve.

## Phase 1 — Core contracts

**Deliverables**
- Versioned task schema.
- Capability manifest schema.
- Execution event schema.
- Policy decision and approval schema.
- Standard error/result envelope.

**Acceptance**
- Schemas validate representative valid and invalid fixtures.
- Contract versioning and compatibility rules are documented.
- No external service is required to validate the contracts.

## Phase 2 — Orchestration kernel

**Deliverables**
- Task graph and lifecycle state machine.
- Dependency scheduler.
- Cancellation and bounded retry behavior.
- Execution journal interface.

**Acceptance**
- State transitions reject invalid paths.
- Dependencies gate task execution.
- Retries are limited to safe/idempotent operations.
- Unit tests cover success, failure, cancellation, and recovery.

## Phase 3 — Capability registry and policy

**Deliverables**
- Capability registration and discovery.
- Health and availability status.
- Permission declarations.
- Deny-by-default policy evaluation.
- Approval gates for consequential operations.

**Acceptance**
- Unregistered and unhealthy capabilities cannot be invoked.
- Capability permissions are enforced by adapters.
- Privileged actions require scoped approval.
- Policy tests cover allow, deny, and approval-required outcomes.

## Phase 4 — LMLM integration

**Deliverables**
- Versioned LMLM model/runtime adapter contract.
- Local inference request/response path.
- Resource and device capability reporting.
- Model/runtime health and compatibility checks.

**Acceptance**
- LMLM remains the core model path.
- Adapter tests run without requiring a remote model provider.
- Model loading and inference failures are surfaced safely.
- No large model or GPU allocation occurs during package import.

## Phase 5 — Specialist workflows

**Deliverables**
- Software engineering specialist.
- AI/model research specialist.
- Blockchain specialist.
- Automation specialist.
- Multimodal creation specialist.
- DevOps/security specialist.

**Acceptance**
- Each specialist has bounded input/output contracts.
- Required tools and permissions are declared.
- Specialists cannot bypass orchestrator policy.
- Domain-specific tests and evaluation fixtures exist.

## Phase 6 — Tool adapters and integrations

**Deliverables**
- Repository adapter.
- Local filesystem/workspace adapter.
- CI adapter.
- Documentation and research adapters.
- Optional external service adapters.

**Acceptance**
- Read and write permissions are separate.
- Repository operations are branch/path scoped.
- External integrations are optional and can be disabled independently.
- Credentials are provided securely at runtime.

## Phase 7 — Memory and knowledge

**Deliverables**
- Project-scoped memory interface.
- Decision and artifact records.
- Provenance and confidence metadata.
- Retention and deletion controls.

**Acceptance**
- Cross-project leakage tests pass.
- Every retained fact has source/provenance metadata.
- Sensitive data is excluded or redacted.
- Deletion and correction behavior is tested.

## Phase 8 — Execution workers

**Deliverables**
- Isolated worker interface.
- Resource quotas and network policy.
- Artifact import/export.
- Cancellation and cleanup.

**Acceptance**
- Worker cannot access host secrets or unmounted paths.
- Network access is denied unless allowlisted.
- Resource exhaustion is bounded.
- Cleanup runs after success, failure, and cancellation.

## Phase 9 — Evaluation and observability

**Deliverables**
- Structured event logs and traces.
- Task-level metrics and health checks.
- Evaluation datasets and regression suites.
- Evidence-linked execution reports.

**Acceptance**
- Reports distinguish planned, attempted, succeeded, failed, and unverified actions.
- Evaluation is repeatable.
- Logs contain no secrets.
- Failures can be traced to a task and capability.

## Phase 10 — Release readiness

**Deliverables**
- Reproducible build and test pipeline.
- Threat model and security test report.
- Versioning and migration policy.
- Installation and operations documentation.
- Release checklist and rollback procedure.

**Acceptance**
- CI validates contracts, tests, lint, and packaging.
- Security-critical controls have automated tests.
- Installation works in a documented clean environment.
- Release and rollback procedures are reviewed.

## Current status

The documentation foundation is being established on an isolated feature branch. Runtime phases remain planned until their code and tests are delivered.
