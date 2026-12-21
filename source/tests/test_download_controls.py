"""Check that the frontend receives the Windows process controls."""

import unittest

import download_controls
import download_controls_windows


class ProcessBackendTests(unittest.TestCase):
    def test_public_exports_preserve_the_windows_backend(self):
        for name in (
            "ProcessResult", "VIDEO_ONLY_OUTPUT", "VIDEO_ONLY_SELECTORS",
            "build_video_only_command", "run_process_with_pause", "WindowsProcessTree",
        ):
            with self.subTest(name=name):
                self.assertIn(name, download_controls.__all__)
                self.assertIs(getattr(download_controls, name), getattr(download_controls_windows, name))


if __name__ == "__main__":
    unittest.main()
