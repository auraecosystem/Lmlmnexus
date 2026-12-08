# LMLM Nexus Configuration

## Purpose

LMLM Nexus uses INI as an optional, human-editable format for local application
settings. The supported implementation is `nexus_core.config`, which delegates
syntax parsing to Python 3.11+'s standard-library `configparser`.

This is a configuration-loading utility, not a package manifest, policy engine,
secret manager, plugin loader, or execution system.

## API

```python
from nexus_core.config import load_ini, parse_ini

config = load_ini("nexus.ini")
backend = config.get("runtime", "backend", fallback="local")

inline = parse_ini("[runtime]\nbackend = local\n")
```

- `load_ini(path)` reads one explicit UTF-8 file. Missing files, decoding
  failures, and malformed INI raise errors to the caller.
- `parse_ini(text)` parses one INI document already held in memory.
- Both reject duplicate sections and duplicate options.
- Percent-based interpolation is disabled. Values such as `%(root)s` and
  `100%` remain literal strings.
- The standard `DEFAULT` section is supported.
- Option names use the standard library's default case-insensitive behavior.

## Security and trust boundaries

INI values are untrusted data. Parsing does not execute Python, shell commands,
templates, plugins, or other code. The loader does not expand environment
variables, follow includes, fetch remote resources, or resolve paths embedded
inside values.

Configuration must not grant permissions or override authorization. The
Nexus policy engine remains authoritative. Any future setting that selects a
tool, model adapter, filesystem path, network destination, or execution mode
must be validated against a separately defined schema and policy before use.
Secrets should be supplied through an approved secret provider or runtime
environment, not committed in INI files.

The loader opens the exact path supplied by its caller. Callers that accept
user-controlled paths must enforce their own workspace/path restrictions
before calling it.

## Historical source

The repository also contains `. Config/Parser.py`, a legacy Python 2-era
ConfigParser implementation. It is retained as historical source and is not
imported by the Nexus package. New code must use `nexus_core.config` and the
current Python standard library; do not copy the legacy implementation into
the runtime.

## Scope limits

This API intentionally provides parsing and file loading only. It does not
define a complete Nexus settings schema, merge multiple files, interpolate
variables, read environment variables, or apply configuration to live
services. Those behaviors require explicit contracts and tests before
implementation.
