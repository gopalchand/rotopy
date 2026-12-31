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


if __name__ == '__main__':
    unittest.main()
