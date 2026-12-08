from __future__ import annotations

import tempfile
import unittest
from configparser import DuplicateOptionError, DuplicateSectionError, MissingSectionHeaderError
from pathlib import Path

from nexus_core.config import load_ini, parse_ini


class ParseIniTests(unittest.TestCase):
    def test_parses_sections_and_values(self) -> None:
        config = parse_ini(
            "[runtime]\n"
            "backend = local\n"
            "context_length = 32768\n"
        )

        self.assertEqual(config.get("runtime", "backend"), "local")
        self.assertEqual(config.getint("runtime", "context_length"), 32768)

    def test_percent_values_are_literal_without_interpolation(self) -> None:
        config = parse_ini(
            "[paths]\n"
            "template = %(root)s/models/100%\n"
        )

        self.assertEqual(
            config.get("paths", "template"),
            "%(root)s/models/100%",
        )

    def test_default_section_values_are_inherited(self) -> None:
        config = parse_ini(
            "[DEFAULT]\n"
            "encoding = utf-8\n"
            "\n"
            "[runtime]\n"
            "backend = local\n"
        )

        self.assertEqual(config.get("runtime", "encoding"), "utf-8")

    def test_duplicate_sections_are_rejected(self) -> None:
        with self.assertRaises(DuplicateSectionError):
            parse_ini("[runtime]\na = 1\n[runtime]\nb = 2\n")

    def test_duplicate_options_are_rejected(self) -> None:
        with self.assertRaises(DuplicateOptionError):
            parse_ini("[runtime]\nbackend = local\nbackend = remote\n")

    def test_missing_section_header_is_rejected(self) -> None:
        with self.assertRaises(MissingSectionHeaderError):
            parse_ini("backend = local\n")

    def test_non_string_input_is_rejected(self) -> None:
        with self.assertRaises(TypeError):
            parse_ini(123)  # type: ignore[arg-type]


class LoadIniTests(unittest.TestCase):
    def test_loads_utf8_file(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "settings.ini"
            path.write_text("[model]\nname = LMLM Ω\n", encoding="utf-8")

            config = load_ini(path)

        self.assertEqual(config.get("model", "name"), "LMLM Ω")

    def test_missing_file_is_not_silently_ignored(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "missing.ini"

            with self.assertRaises(FileNotFoundError):
                load_ini(path)


if __name__ == "__main__":
    unittest.main()
