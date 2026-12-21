#!/usr/bin/env python3

"""Regression tests for trusted packaged FFmpeg and source fallbacks."""

import os
import sys
import tempfile
import types
import unittest
from pathlib import Path
from unittest import mock

import runtime_compat


class FfmpegResolutionTests(unittest.TestCase):
    executable_name = "ffmpeg.exe"

    @staticmethod
    def _make_executable(path):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(b"test executable")
        path.chmod(0o755)

    def test_frozen_app_uses_only_bundled_ffmpeg(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            bundled = root / "bundle" / "bin" / self.executable_name
            external = root / "external" / self.executable_name
            self._make_executable(bundled)
            self._make_executable(external)
            with mock.patch.dict(os.environ, {"BILIBILI_DOWNLOADER_FFMPEG": str(external)}, clear=True), \
                    mock.patch.object(sys, "frozen", True, create=True), \
                    mock.patch.object(sys, "_MEIPASS", str(root / "bundle"), create=True), \
                    mock.patch.object(runtime_compat.shutil, "which", side_effect=AssertionError("untrusted PATH")):
                resolved = runtime_compat.configure_ffmpeg()
                self.assertEqual(os.environ["FFMPEG_BINARY"], str(bundled.resolve()))
                self.assertEqual(os.environ["IMAGEIO_FFMPEG_EXE"], str(bundled.resolve()))
            self.assertEqual(resolved, str(bundled.resolve()))

    def test_frozen_app_rejects_external_ffmpeg_when_bundle_is_incomplete(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            external = root / "external" / self.executable_name
            self._make_executable(external)
            with mock.patch.dict(os.environ, {"BILIBILI_DOWNLOADER_FFMPEG": str(external)}, clear=True), \
                    mock.patch.object(sys, "frozen", True, create=True), \
                    mock.patch.object(sys, "_MEIPASS", str(root / "missing"), create=True):
                with self.assertRaisesRegex(RuntimeError, "应用包内缺少可执行的 FFmpeg"):
                    runtime_compat.configure_ffmpeg()

    def test_source_honors_explicit_executable_with_spaces_and_chinese(self):
        with tempfile.TemporaryDirectory(prefix="FFmpeg 测试 ") as temporary:
            executable = Path(temporary) / self.executable_name
            self._make_executable(executable)
            with mock.patch.dict(os.environ, {"BILIBILI_DOWNLOADER_FFMPEG": str(executable)}, clear=True), \
                    mock.patch.object(sys, "frozen", False, create=True):
                self.assertEqual(runtime_compat.configure_ffmpeg(), str(executable.resolve()))

    def test_source_can_use_imageio_wheel_without_path_install(self):
        with tempfile.TemporaryDirectory() as temporary:
            executable = Path(temporary) / self.executable_name
            self._make_executable(executable)
            with mock.patch.dict(os.environ, {}, clear=True), \
                    mock.patch.object(sys, "frozen", False, create=True), \
                    mock.patch.object(runtime_compat.shutil, "which", return_value=None), \
                    mock.patch.object(runtime_compat, "_is_executable", side_effect=lambda path: str(path) == str(executable)), \
                    mock.patch.dict(sys.modules, {"imageio_ffmpeg": types.SimpleNamespace(
                        get_ffmpeg_exe=mock.Mock(return_value=str(executable))
                    )}):
                self.assertEqual(runtime_compat.configure_ffmpeg(), str(executable.resolve()))


if __name__ == "__main__":
    unittest.main()
