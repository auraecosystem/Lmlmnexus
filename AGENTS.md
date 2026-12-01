# Agent Instructions — LMLM Nexus

## Mission

Work on LMLM Nexus as an independent orchestration system for the LMLM ecosystem. Preserve LMLM as the core model/execution infrastructure and Nexus as the planning, routing, governance, coordination, and verification layer.

## Mandatory workflow

1. Inspect the actual repository state, branch, relevant files, tests, and project conventions before changing anything.
2. Restate the intended outcome as concrete deliverables and acceptance criteria.
3. Prefer the smallest coherent change. Preserve existing behavior unless a justified migration is documented.
4. Keep project scopes and repositories independent. Do not silently import unrelated source projects or add external model dependencies as replacements for in-built LMLM capabilities.
5. Treat tools, connectors, models, agents, memory providers, and execution environments as unavailable until the current environment confirms them.
6. Require explicit authorization before destructive operations, publishing, deployments, financial/blockchain transactions, permission changes, or production writes.
7. Never put credentials, access tokens, private keys, or sensitive user data in source, prompts, test fixtures, or logs.
8. Add tests and documentation for behavior changes.
9. Run available formatters, linters, tests, and builds. Record exact commands and outcomes. Do not claim unrun checks passed.
10. Review the diff and report changed files, verification evidence, limitations, and follow-up work.

## Architecture boundaries

- The orchestrator coordinates; it should not become a monolithic implementation of every specialist.
- Specialist domains are registered capabilities with explicit input/output contracts.
- Model adapters isolate model-specific APIs from planning and policy.
- Tool adapters isolate external integrations and must declare permissions and side effects.
- Policy checks happen before execution, not after.
- Memory records require provenance, scope, retention rules, and access controls.
- Verification is independent of the component that performed the action where practical.
- A plan, proposal, or documentation statement is not evidence that a capability exists.

## Definition of done

A change is complete only when:
- implementation and documentation agree;
- relevant tests pass, or unavailable tests are explicitly identified;
- security and permission implications are reviewed;
- the diff contains no unrelated changes; and
- the final report separates completed work, test evidence, and blockers.
