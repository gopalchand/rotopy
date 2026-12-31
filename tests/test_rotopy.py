"""
Unit tests for rotopy.py.

Run from the repository root with either:
    python -m unittest discover -s tests -v
    python -m pytest tests
"""

import contextlib
import io
import os
import sys
import tempfile
import unittest

# Make the repository root importable regardless of the caller's working directory
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import rotopy  # noqa: E402  pylint: disable=wrong-import-position


class SdExtractParametersTests(unittest.TestCase):
    """Tests for sd_extract_parameters()."""

    def test_extracts_all_known_parameters(self):
        parameters = ("Steps: 20, Sampler: Euler a, CFG scale: 7, Seed: 123456, "
                     "Size: 512x512, Model hash: abcdef, Denoising strength: 0.5, "
                     "Model: dreamshaper")
        result = rotopy.sd_extract_parameters(parameters)
        self.assertEqual(result, {
            "Sampler": "Euler a",
            "Model": "dreamshaper",
            "Steps": "20",
            "Seed": "123456",
            "CFG scale": "7",
            "Denoising strength": "0.5",
        })

    def test_ignores_unknown_parameters(self):
        result = rotopy.sd_extract_parameters("Size: 512x512, Seed: 1")
        self.assertEqual(result, {"Seed": "1"})

    def test_returns_empty_dict_for_unrelated_text(self):
        self.assertEqual(rotopy.sd_extract_parameters("nothing relevant here"), {})


class LogMessageTests(unittest.TestCase):
    """Tests for log_message(): informational output on stdout, diagnostics on stderr."""

    def log(self, level, message, verbose=False):
        """Call log_message() and return (stdout, stderr) text it produced."""
        original_verbose = rotopy.VERBOSE_MODE
        rotopy.VERBOSE_MODE = verbose
        try:
            stdout, stderr = io.StringIO(), io.StringIO()
            with contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(stderr):
                rotopy.log_message(level, message)
            return stdout.getvalue(), stderr.getvalue()
        finally:
            rotopy.VERBOSE_MODE = original_verbose

    def test_info_goes_to_stdout(self):
        stdout, stderr = self.log(rotopy.MESSAGE_INFO, "hello")
        self.assertEqual(stdout, "hello\n")
        self.assertEqual(stderr, "")

    def test_error_goes_to_stderr(self):
        stdout, stderr = self.log(rotopy.MESSAGE_ERROR, "boom")
        self.assertEqual(stdout, "")
        self.assertEqual(stderr, "Error: boom\n")

    def test_warning_goes_to_stderr(self):
        stdout, stderr = self.log(rotopy.MESSAGE_WARN, "careful")
        self.assertEqual(stdout, "")
        self.assertEqual(stderr, "Warning: careful\n")

    def test_debug_goes_to_stderr_only_when_verbose(self):
        stdout, stderr = self.log(rotopy.MESSAGE_DEBUG, "detail", verbose=False)
        self.assertEqual((stdout, stderr), ("", ""))

        stdout, stderr = self.log(rotopy.MESSAGE_DEBUG, "detail", verbose=True)
        self.assertEqual(stdout, "")
        self.assertEqual(stderr, "DEBUG: detail\n")


class BackupFileTests(unittest.TestCase):
    """Tests for create_backup_directory() and backup_file()."""

    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp_dir.cleanup)
        self.input_dir = self.temp_dir.name
        with open(os.path.join(self.input_dir, "a.png"), "w", encoding="utf-8") as f:
            f.write("original")

    def read(self, *parts):
        with open(os.path.join(*parts), encoding="utf-8") as f:
            return f.read()

    def test_backup_copies_file_into_bak_subdirectory(self):
        self.assertTrue(rotopy.backup_file(self.input_dir, "a.png"))
        self.assertEqual(self.read(self.input_dir, "bak", "a.png"), "original")

    def test_backup_directory_is_only_created_once(self):
        first = rotopy.create_backup_directory(self.input_dir)
        second = rotopy.create_backup_directory(self.input_dir)  # already exists, not an error
        self.assertEqual(first, second)
        self.assertTrue(os.path.isdir(first))

    def test_existing_backup_is_not_overwritten(self):
        rotopy.backup_file(self.input_dir, "a.png")
        with open(os.path.join(self.input_dir, "a.png"), "w", encoding="utf-8") as f:
            f.write("changed later")

        created = rotopy.backup_file(self.input_dir, "a.png")

        self.assertFalse(created)
        self.assertEqual(self.read(self.input_dir, "bak", "a.png"), "original")
        self.assertEqual(self.read(self.input_dir, "a.png"), "changed later")


if __name__ == '__main__':
    unittest.main()
