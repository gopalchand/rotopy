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


if __name__ == '__main__':
    unittest.main()
