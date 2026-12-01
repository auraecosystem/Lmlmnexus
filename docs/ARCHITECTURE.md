# LMLM Nexus Architecture

## 1. Purpose

LMLM Nexus is the orchestration and engineering control layer for work across the LMLM ecosystem. It translates objectives into governed execution plans, selects capabilities, coordinates work, validates results, and maintains project-scoped knowledge.

LMLM remains the core model and execution infrastructure. Nexus does not redefine LMLM as a model marketplace or make third-party model services mandatory.

## 2. Logical architecture

```text
                 User / Project
                       |
                Intent Interface
                       |
                Orchestration API
                       |
          +------------+-------------+
          |            |             |
       Planner      Scheduler     Project Context
          |            |             |
          +------------+-------------+
                       |
                Policy Engine
                       |
                Capability Router
                       |
       +---------------+----------------+
       |               |                |
  Model Adapters  Specialist Agents  Tool Adapters
       |               |                |
       +---------------+----------------+
                       |
                Execution Manager
                       |
             Verification / Evaluator
                       |
            Artifact + Event Recording
                       |
                Memory Providers
                       |
                 Report Interface
```

This is a logical target architecture, not a statement that each service is implemented.

## 3. Components and responsibilities

### Intent interface
Accepts a user objective, supporting files, constraints, project identity, and requested execution mode. It validates that the request is sufficiently specified before dispatch.

### Orchestrator
Owns the workflow state machine. It creates a task graph, tracks dependencies, handles retries under policy, and coordinates specialist work. It must not bypass policy or directly execute arbitrary shell/code.

### Planner and scheduler
The planner decomposes objectives into tasks and acceptance criteria. The scheduler orders tasks based on dependencies, resource constraints, priorities, and deadlines. Plans remain revisable until execution begins.

### Project context
Provides scoped repository metadata, decisions, requirements, artifacts, and prior execution records. Context must be scoped to the correct project and source.

### Policy engine
Evaluates identity, authorization, risk, requested side effects, data classification, and approval requirements. The default for unknown or unclassified actions is deny or require review.

### Capability registry and router
Stores capability declarations: identifier, version, domain, input/output schema, availability, permissions, resource requirements, and health. Routing selects only capabilities that are registered, available, and permitted.

### Model adapters
Provide a stable interface to in-built LMLM model/runtime components and any explicitly enabled optional model backends. Adapter contracts isolate model-specific details. External models are optional integrations, never implicit replacements for LMLM.

### Specialist agents
Implement bounded domain workflows such as software engineering, AI research, blockchain analysis, automation, multimodal creation, and DevOps. Each specialist declares tools, permissions, expected outputs, and verification requirements.

### Tool adapters
Wrap repository hosts, CI systems, filesystems, browsers, databases, and other services. Each adapter declares read/write behavior, scopes, and side effects. Credentials are supplied by secure runtime configuration, never embedded in repository files.

### Execution manager
Runs approved tasks in bounded environments, records start/end state, captures structured outputs, enforces time/resource limits, and handles cancellation. Arbitrary code execution requires an isolated runtime.

### Verification and evaluation
Checks deliverables against acceptance criteria using tests, builds, static analysis, policy checks, and independent inspection. It reports evidence and confidence without upgrading unverified claims.

### Memory and artifact providers
Persist approved project knowledge, decisions, execution events, and artifacts. Providers are pluggable; retention, deletion, provenance, and access controls are explicit.

## 4. Capability contract

Every executable capability should publish a machine-readable declaration equivalent to:

```yaml
id: software.repository_audit
version: 1.0.0
domain: software_engineering
status: experimental
input_schema: schemas/repository-audit-input.schema.json
output_schema: schemas/repository-audit-output.schema.json
permissions:
  - repository.read
side_effects: []
verification:
  required: true
```

The example is a contract illustration, not a registered live capability.

A capability must not advertise a permission it does not enforce. The registry should distinguish at least: planned, implemented, enabled, healthy, degraded, and disabled.

## 5. Task and execution state

Suggested task states:

- `proposed`
- `planned`
- `awaiting_approval`
- `ready`
- `running`
- `verifying`
- `succeeded`
- `failed`
- `blocked`
- `cancelled`

State transitions must be validated. A task cannot enter `running` until dependencies are satisfied and policy approval is present.

## 6. Event and provenance model

Record events for plan creation, capability selection, policy decisions, approvals, execution, verification, and artifact publication. Events should include a timestamp, project/task identifiers, actor or capability identity, action, outcome, and references to evidence. Avoid storing secrets or unnecessary personal data.

## 7. Deployment topology

The architecture should support local-first operation. Core orchestration and model execution should be deployable in a user-controlled environment. Remote connectors are optional and isolated behind adapters. A remote dependency must not silently become a requirement for local model execution.

## 8. Architectural quality attributes

- **Security:** least privilege, deny-by-default policy, isolation, auditable actions.
- **Modularity:** independently testable orchestrator, registry, adapters, and providers.
- **Portability:** explicit runtime interfaces and minimal platform assumptions.
- **Reliability:** bounded retries, cancellation, idempotency, durable task state.
- **Observability:** structured events, traces, health, and evidence links.
- **Reproducibility:** pinned versions, deterministic tests where possible, recorded environment.
- **Extensibility:** versioned contracts and compatibility rules.
