"""Safe, explicit INI configuration loading for LMLM Nexus.

Configuration files are data only. This module does not execute values, load
plugins, resolve environment variables, or grant runtime permissions.
"""

from __future__ import annotations

from configparser import ConfigParser
from pathlib import Path


def _new_parser() -> ConfigParser:
    """Create a strict parser with implicit interpolation disabled."""
    return ConfigParser(
        interpolation=None,
        strict=True,
        empty_lines_in_values=False,
    )


def parse_ini(text: str, *, source: str = "<string>") -> ConfigParser:
    """Parse one INI document from text.

    Duplicate sections and options are rejected. Percent signs are treated as
    literal characters; callers must perform any required substitution
    explicitly after parsing and validation.
    """
    if not isinstance(text, str):
        raise TypeError("INI content must be a string")

    parser = _new_parser()
    parser.read_string(text, source=source)
    return parser


def load_ini(path: str | Path) -> ConfigParser:
    """Load one UTF-8 INI document from an explicit filesystem path.

    Missing files and parsing/decoding errors are raised to the caller rather
    than silently ignored.
    """
    config_path = Path(path)
    parser = _new_parser()

    with config_path.open("r", encoding="utf-8") as stream:
        parser.read_file(stream, source=str(config_path))

    return parser
