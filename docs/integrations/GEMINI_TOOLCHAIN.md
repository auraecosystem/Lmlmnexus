# Gemini Development Toolchain (Optional)

## Purpose

This integration gives a coding agent access to Gemini API documentation and development guidance, plus an optional terminal CLI. It is an optional developer-tool integration for LMLM Nexus. It does not replace LMLM Core, add a mandatory model dependency, or change the Nexus orchestration runtime.

## Components

| Component | Role | Runtime status in Nexus |
|---|---|---|
| Gemini API Docs MCP | Retrieve current Gemini API documentation through MCP | External developer tool; not a Nexus runtime adapter |
| Gemini API Dev skill | Supply Gemini SDK syntax and implementation guidance to a coding agent | Agent-side guidance; not executable Nexus capability |
| Antigravity plugin | Install the Gemini skill bundle in Antigravity | Optional host-specific installation |
| Gemini API CLI | Invoke Gemini API workflows from a developer terminal | External CLI; not invoked by Nexus |

All components are opt-in and must be installed in the environment where the coding agent or CLI will run.

## Installation

### MCP documentation server

```bash
npx add-mcp "https://gemini-api-docs-mcp.dev"
```

Register this MCP server only in the intended coding-agent host. Review the host's generated configuration and grant only the permissions needed for documentation retrieval.

### Gemini API development skill

```bash
npx skills add google-gemini/gemini-skills --skill gemini-api-dev
```

The skill supplies development instructions to compatible coding agents. Treat its content as reference material, not as an authority to override repository policy, security controls, or user authorization.

### Antigravity

For Antigravity environments:

```bash
agy plugin install https://github.com/google-gemini/gemini-skills
```

This is an alternative host-specific installation path; it is not required when the skill is already installed through another compatible host.

### Gemini API CLI

Avoid piping a remote installer directly into a shell. Download it, inspect it, then execute it:

```bash
curl -fsSL https://raw.githubusercontent.com/google-gemini/gemini-api-cli/main/scripts/install.sh -o install-gemini-api-cli.sh
less install-gemini-api-cli.sh
bash install-gemini-api-cli.sh
```

Remove the installer after reviewing and completing installation:

```bash
rm install-gemini-api-cli.sh
```

## Nexus integration boundary

The current Nexus runtime does not implement model-provider adapters or arbitrary CLI execution. Therefore:

1. Installing these tools does not register a runnable Nexus capability.
2. Nexus must not invoke the Gemini CLI or MCP server merely because the software is present.
3. Any future Gemini model adapter must implement the versioned model-adapter contract and be explicitly enabled.
4. API credentials must be supplied through a secure runtime secret provider or environment injection; never commit keys to this repository, MCP configuration examples, prompts, tests, or logs.
5. Network access, model invocation, and any write-capable tool action must be separately authorized by Nexus policy.
6. LMLM remains the primary model/runtime path. Gemini is an optional provider integration, not a replacement.

## Verification checklist

After installation, verify each component independently:

- [ ] The coding-agent host lists the Gemini documentation MCP server as connected.
- [ ] The agent can retrieve a current Gemini API documentation page.
- [ ] The agent recognizes the `gemini-api-dev` skill and can apply its guidance.
- [ ] If using Antigravity, the plugin is visible in its plugin inventory.
- [ ] The Gemini CLI is available in a new terminal session and reports its version/help output.
- [ ] No API key is present in repository files, shell history, logs, or committed configuration.
- [ ] Nexus runtime behavior remains unchanged when the optional tools are absent.

## Status

**Documentation only.** This page records an optional developer-tool setup. No Gemini runtime adapter, automatic tool invocation, credential handling implementation, or provider-specific execution capability is claimed to exist.
