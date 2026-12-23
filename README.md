# LMLM Nexus

**LMLM Nexus is a modular orchestration and engineering workbench for the LMLM ecosystem.** It coordinates research, software engineering, AI/model development, blockchain engineering, automation, multimodal creation, testing, security, and release preparation through explicit workflows and capability boundaries.

> **Core principle:** LMLM is the core model and execution infrastructure. LMLM Nexus is the orchestration layer that plans work, routes tasks to available capabilities, governs execution, and verifies outcomes.

## Project status

This repository contains the architecture, operating model, governance rules, and the initial executable orchestration runtime. Implemented code is deliberately narrower than the target architecture: the current runtime provides task lifecycle management, optional SQLite-backed task/event persistence, capability registration, fail-closed permission evaluation, Ed25519 approval verification, and strict INI configuration loading. It does not yet execute model calls, tools, or arbitrary code.

## Core responsibilities

- **Orchestrate:** decompose objectives into bounded tasks with dependencies and acceptance criteria.
- **Route:** select registered capabilities only when enabled and healthy.
- **Govern:** evaluate permissions and require explicit approval for side-effecting operations.
- **Verify:** track task verification as an explicit lifecycle state.
- **Report:** retain structured task events with actor, outcome, and timestamp.

## Runtime foundation

The Python 3.11+ package uses the standard library for core orchestration and `cryptography` for Ed25519 approval verification:

- `nexus_core.models` — versioned task, capability, policy, and event contracts.
- `nexus_core.engine` — task state machine, dependency-aware readiness, and optional durable-store integration.
- `nexus_core.registry` — capability registration and health-gated resolution.
- `nexus_core.policy` — fail-closed permission checks and approval gates.
- `nexus_core.approval` — Ed25519 signature verification, trusted issuer/key-ID rotation, principal allowlists, and task-scope authorization.
- `nexus_core.store` — SQLite persistence with atomic task/event commits and schema versioning.
- `nexus_core.config` — strict UTF-8 INI parsing/loading with duplicate rejection and interpolation disabled.

See [Configuration](docs/CONFIGURATION.md) for the configuration API and its security boundaries.

The task engine records lifecycle state; it is not an execution sandbox. No capability is automatically invoked by creating or admitting a task. Model adapters, tool adapters, isolated workers, distributed scheduling, and production identity proofing/key provisioning remain future milestones. The Ed25519 verifier is production-oriented cryptographic enforcement, but deployments must provision issuer public keys and implement the scope-authorization callback from authoritative identity/authorization data.

## Architecture at a glance

```text
User / Project Objective
          |
          v
   Nexus Orchestrator
          |
   +------+-------+----------------+
   |              |                |
Planner       Capability       Policy &
& Scheduler   Registry         Governance
   |              |                |
   +--------------+----------------+
                  |
           Execution Router
                  |
       +----------+-----------+
       |          |           |
    LMLM Core  Specialist   Tool / App
    adapters   agents       adapters
       |          |           |
       +----------+-----------+
                  |
          Verification Layer
                  |
        Memory + Artifact Store
                  |
           Execution Report
```

The diagram is conceptual. It does not imply that all adapters, agents, or runtime services already exist.

## Specialist domains

| Domain | Responsibility |
|---|---|
| AI and model engineering | Model architecture, tokenization, training, inference, evaluation |
| Software engineering | Repository analysis, architecture, implementation, debugging, testing |
| Blockchain | Protocols, smart contracts, wallets, RPC, chain data and security |
| Automation | Workflow design, integrations, scheduling and controlled actions |
| Multimodal creation | Image, video, document, presentation and media workflows |
| Research | Literature analysis, hypothesis development, formalization and benchmarks |
| DevOps and security | CI/CD, reproducible builds, threat modeling, observability and release readiness |

Specialists are capability profiles, not assumed autonomous services. A specialist is runnable only when its implementation and required tools are available.

## Execution lifecycle

1. **Discover** — inspect the request, project context, repository and available tools.
2. **Analyze** — identify constraints, dependencies, risks and unknowns.
3. **Plan** — produce tasks, ordering, owners/capabilities and acceptance criteria.
4. **Authorize** — check policy and obtain approval for consequential actions.
5. **Execute** — perform bounded operations and record their outputs.
6. **Verify** — run relevant tests and inspect resulting state.
7. **Learn** — record durable decisions and project knowledge with provenance.
8. **Report** — state what changed, what passed, what failed and what remains.

## Repository map

- `AGENTS.md` — repository-level instructions for AI coding agents.
- `nexus_core/` — implemented core contracts, task engine, registry, policy, approval verification, and configuration.
- `tests/` — unit and security regression tests.
- `docs/ARCHITECTURE.md` — system components, boundaries and data flow.
- `docs/CONFIGURATION.md` — INI configuration API and trust boundaries.
- `docs/OPERATING_MODEL.md` — orchestration lifecycle and execution contracts.
- `docs/SECURITY_MODEL.md` — trust boundaries, permissions and safety controls.
- `docs/APPROVAL_ISSUER_INTEGRATION.md` — trusted issuer, authentication, signing-key custody, enrollment, rotation, and revocation requirements; design contract only.
- `docs/RUNTIME_FOUNDATION.md` — implemented runtime scope and limitations.
- `docs/SQLITE_STORAGE.md` — persistence contract, local security, and operational limits.
- `docs/MASTER_ROADMAP.md` — staged implementation plan and acceptance criteria.
- `docs/integrations/GEMINI_TOOLCHAIN.md` — optional Gemini documentation MCP, development skill, Antigravity plugin, and CLI setup.
- `docs/integrations/ZAMBO_MCP.md` — optional Zambo MCP provider integration design and security/implementation contract; documentation only until a runtime adapter is implemented.
- `docs/Build_roadmap.md` — previously existing roadmap material; retained as historical input pending reconciliation.

## Operating principles

- Security before features.
- Simplicity before unnecessary complexity.
- Working code before optimization.
- Tests before deployment.
- Documentation before release.
- Inspect before editing; preserve existing behavior.
- Keep projects and repositories independently scoped.
- Do not expose credentials, private keys, or sensitive user data.
- Never report an action or test as successful without evidence.

## Quick start

```bash
python -m pip install -e .
python -m unittest discover -s tests -v
```

## Contribution

Changes should be focused, documented, tested where executable, and reviewed before merge. See [AGENTS.md](AGENTS.md) and the architecture documents under [docs](docs/).
