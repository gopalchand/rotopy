"""
Unit tests for rotopy.py.

Run from the repository root with either:
    python -m unittest discover -s tests -v
    python -m pytest tests
"""

import contextlib
import io
import json
import os
import shutil
import sys
import tempfile
import unittest
from unittest import mock

import cv2
import numpy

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


class GetAnnotationTextTests(unittest.TestCase):
    """Tests for get_annotation_text()."""

    PARAMS = {"Steps": "20", "Sampler": "Euler a", "CFG scale": "7", "Seed": "123",
              "Model": "dreamshaper", "Denoising strength": "0.5"}

    def test_uses_source_file_instead_of_renamed_png_filename(self):
        json_data = dict(self.PARAMS, SourceFile=os.path.join("input", "00001-111.png"))
        text = rotopy.get_annotation_text(json_data, "231228100000")
        self.assertTrue(text.startswith(os.path.join("input", "00001-111.png") + " | Steps 20 | CFG 7 |"))
        self.assertIn("Sampler Euler a | Seed 123", text)
        self.assertNotIn("231228100000", text)

    def test_falls_back_to_png_filename_for_older_json_files(self):
        text = rotopy.get_annotation_text(self.PARAMS, "231228100000")
        self.assertTrue(text.startswith("231228100000 | Steps 20"))

    def test_empty_text_without_parameters(self):
        self.assertEqual(rotopy.get_annotation_text({"SourceFile": "a.png"}, "a"), "")
        # JSON files written before the SourceFile change contained the string 'None'
        self.assertEqual(rotopy.get_annotation_text("None", "a"), "")


class MainPipelineTests(unittest.TestCase):
    """End-to-end run of main() on real PNG files (exiftool is replaced by a stub)."""

    PARAMS = "Steps: 20, Sampler: Euler a, CFG scale: 7, Seed: 123, Model: dreamshaper"

    def setUp(self):
        if os.name != "nt" or shutil.which("ffmpeg.exe") is None:
            self.skipTest("full pipeline test needs Windows (cmd 'type') and ffmpeg on PATH")
        self.temp_dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp_dir.cleanup)
        self.input_dir = self.temp_dir.name
        self.output_dir = os.path.join(self.input_dir, "out")
        os.mkdir(self.output_dir)
        # ffmpeg needs a reasonably sized JPEG stream to recognise the piped images
        rng = numpy.random.default_rng(1)
        image = rng.integers(0, 256, (256, 256, 3), dtype=numpy.uint8)
        for name in ("00001-111.png", "00002-222.png"):
            cv2.imwrite(os.path.join(self.input_dir, name), image)

        # each file gets its own modify date so that --rename produces unique names
        modify_dates = {"00001-111.png": "2023:12:28 10:00:00+00:00",
                        "00002-222.png": "2023:12:28 10:01:00+00:00"}

        def fake_exif_tags(file_path, _tags):
            return {"SourceFile": file_path,
                    "FileModifyDate": modify_dates[os.path.basename(file_path)],
                    "Parameters": self.PARAMS}
        patcher = mock.patch.object(rotopy, "get_png_exif_tags", side_effect=fake_exif_tags)
        patcher.start()
        self.addCleanup(patcher.stop)

        # Save and restore the module level options that main() reads
        options = {"INPUT_DIR": self.input_dir, "OUTPUT_DIR": self.output_dir, "RENAME_MODE": True,
                   "ANNOTATE_MODE": True, "KEEPJSON_MODE": True, "MOVIE_FILE": "output.mkv",
                   "FRAMERATE_VAL": 1, "OVERWRITE_MOVIE_MODE": True, "VERBOSE_MODE": False}
        self._saved = {name: getattr(rotopy, name) for name in options}
        self.addCleanup(lambda: [setattr(rotopy, n, v) for n, v in self._saved.items()])
        for name, value in options.items():
            setattr(rotopy, name, value)

    def test_json_stores_source_file_and_pipeline_completes(self):
        with contextlib.redirect_stdout(io.StringIO()):
            rotopy.main()

        renamed_stem = "231228100000"  # 2023-12-28 10:00:00 formatted with %y%m%d%H%M%S
        with open(os.path.join(self.output_dir, renamed_stem + ".json"), encoding="utf-8") as f:
            json_data = json.load(f)
        # the JSON file keeps the name of the original PNG even though the file was renamed
        self.assertEqual(json_data["SourceFile"], os.path.join(self.input_dir, "00001-111.png"))
        self.assertEqual(json_data["Steps"], "20")
        for expected in (renamed_stem + ".jpg", "231228100100.jpg", "output.mkv"):
            self.assertTrue(os.path.exists(os.path.join(self.output_dir, expected)), expected)
        # the originals were backed up before being renamed
        for original in ("00001-111.png", "00002-222.png"):
            self.assertTrue(os.path.exists(os.path.join(self.input_dir, "bak", original)), original)


if __name__ == '__main__':
    unittest.main()
