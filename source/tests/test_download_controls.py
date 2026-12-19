"""Verify platform routing without importing the other platform's runtime."""

import builtins
import os
from pathlib import Path
import sys
import types
import unittest
from unittest import mock

import download_controls


class ProcessBackendRoutingTests(unittest.TestCase):
    def test_native_backend_exports_keep_frontend_contract(self):
        expected = "download_controls_windows" if os.name == "nt" else "download_controls_posix"
        self.assertEqual(download_controls.run_process_with_pause.__module__, expected)
        self.assertEqual(download_controls.ProcessResult.__module__, expected)
        self.assertEqual(download_controls.build_video_only_command.__module__, expected)

    def test_routes_each_platform_without_importing_foreign_backend(self):
        source = Path(download_controls.__file__).read_text(encoding="utf-8")
        exports = (
            "ProcessResult", "VIDEO_ONLY_OUTPUT", "VIDEO_ONLY_SELECTORS",
            "build_video_only_command", "run_process_with_pause",
            "WindowsProcessTree", "terminate_process_group",
        )
        for name, native, foreign in (
            ("nt", "download_controls_windows", "download_controls_posix"),
            ("posix", "download_controls_posix", "download_controls_windows"),
        ):
            with self.subTest(platform=name):
                os_module = types.ModuleType("os")
                os_module.name = name
                backend = types.ModuleType(native)
                for export in exports:
                    setattr(backend, export, object())
                namespace = {}
                imported = []
                original_import = builtins.__import__

                def record_import(module, *args, **kwargs):
                    imported.append(module)
                    if module in {foreign, "psutil"}:
                        raise AssertionError("Imported foreign process dependency: " + module)
                    return original_import(module, *args, **kwargs)

                with mock.patch.dict(sys.modules, {"os": os_module, native: backend}), \
                        mock.patch("builtins.__import__", side_effect=record_import):
                    exec(compile(source, download_controls.__file__, "exec"), namespace)
                self.assertIs(namespace["run_process_with_pause"], backend.run_process_with_pause)
                self.assertIn(native, imported)
                self.assertNotIn(foreign, imported)


if __name__ == "__main__":
    unittest.main()
