"""The shared launcher imports only the current platform's frontend."""

import io
import unittest
from contextlib import redirect_stdout
from unittest import mock

import bilibili_downloader as launcher


class LauncherTests(unittest.TestCase):
    def test_windows_dispatches_to_windows_cli(self):
        frontend = mock.Mock()
        frontend.cli.return_value = 0
        with mock.patch.object(launcher.sys, "platform", "win32"), mock.patch.object(
            launcher.importlib, "import_module", return_value=frontend
        ) as load:
            self.assertEqual(launcher.main(), 0)
        load.assert_called_once_with("bilibili_ytdlp_windows")
        frontend.cli.assert_called_once_with()

    def test_macos_dispatches_to_macos_cli_and_preserves_exit_code(self):
        frontend = mock.Mock()
        frontend.cli.return_value = 3
        with mock.patch.object(launcher.sys, "platform", "darwin"), mock.patch.object(
            launcher.importlib, "import_module", return_value=frontend
        ) as load:
            self.assertEqual(launcher.main(), 3)
        load.assert_called_once_with("bilibili_ytdlp_macos")

    def test_unsupported_platform_explains_without_importing_a_frontend(self):
        with mock.patch.object(launcher.sys, "platform", "linux"), mock.patch.object(
            launcher.importlib, "import_module"
        ) as load, redirect_stdout(io.StringIO()) as output:
            self.assertEqual(launcher.main(), 1)
        load.assert_not_called()
        self.assertIn("Windows", output.getvalue())
        self.assertIn("macOS", output.getvalue())


if __name__ == "__main__":
    unittest.main()
