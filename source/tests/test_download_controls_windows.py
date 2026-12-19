#!/usr/bin/env python3

import os
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

if os.name != "nt":
    raise unittest.SkipTest("Windows process controls require Windows")

import psutil

import download_controls_windows as controls


class SidecarCommandTests(unittest.TestCase):
    def test_video_only_matches_selected_quality_and_has_no_audio_selector(self):
        command = controls.build_video_only_command(
            ["yt-dlp"], "https://www.bilibili.com/video/BV1cb411V7Lm", "4",
            ["--yes-playlist", "--playlist-items", "1,3"], Path("output"),
        )
        self.assertEqual(command[command.index("--format") + 1], "bv[height<=720]")
        self.assertIn(".video-only-", command[command.index("--output") + 1])
        self.assertIn("--playlist-items", command)
        self.assertEqual(command[-2], "--")


class PauseTests(unittest.TestCase):
    def _tree(self, waits):
        tree = mock.Mock()
        tree.process.wait.side_effect = waits
        tree.pause.return_value = True
        tree.terminate.return_value = 130
        return tree

    def test_control_c_pauses_then_enter_resumes(self):
        tree = self._tree([KeyboardInterrupt(), 0])
        messages = []
        with mock.patch.object(controls, "WindowsProcessTree", return_value=tree):
            result = controls.run_process_with_pause(
                ["yt-dlp", "URL"], prompt=lambda _: "", write=messages.append,
            )
        self.assertEqual(result, controls.ProcessResult(0, False))
        tree.pause.assert_called_once()
        tree.resume.assert_called_once()
        tree.terminate.assert_not_called()
        tree.close.assert_called_once()
        self.assertTrue(any("[继续]" in message for message in messages))

    def test_paused_job_can_exit(self):
        tree = self._tree([KeyboardInterrupt()])
        with mock.patch.object(controls, "WindowsProcessTree", return_value=tree):
            result = controls.run_process_with_pause(
                ["yt-dlp"], prompt=lambda _: "y", write=lambda _: None,
            )
        self.assertEqual(result, controls.ProcessResult(130, True))
        tree.terminate.assert_called_once()
        tree.close.assert_called_once()

    def test_eof_and_second_control_c_while_paused_exit(self):
        for error in (EOFError(), KeyboardInterrupt()):
            with self.subTest(error=type(error).__name__):
                tree = self._tree([KeyboardInterrupt()])
                with mock.patch.object(controls, "WindowsProcessTree", return_value=tree):
                    result = controls.run_process_with_pause(
                        ["yt-dlp"], prompt=mock.Mock(side_effect=error), write=lambda _: None,
                    )
                self.assertTrue(result.cancelled)
                tree.terminate.assert_called_once()

    def test_unexpected_frontend_error_still_cleans_up(self):
        tree = self._tree([KeyboardInterrupt()])
        with mock.patch.object(controls, "WindowsProcessTree", return_value=tree):
            with self.assertRaisesRegex(RuntimeError, "broken prompt"):
                controls.run_process_with_pause(
                    ["yt-dlp"], prompt=mock.Mock(side_effect=RuntimeError("broken prompt")),
                    write=lambda _: None,
                )
        tree.terminate.assert_called_once()
        tree.close.assert_called_once()

    def test_process_that_exits_before_pause_is_returned_normally(self):
        tree = self._tree([KeyboardInterrupt(), 0])
        tree.pause.return_value = False
        with mock.patch.object(controls, "WindowsProcessTree", return_value=tree):
            result = controls.run_process_with_pause(["yt-dlp"])
        self.assertFalse(result.cancelled)
        tree.terminate.assert_not_called()


@unittest.skipUnless(os.name == "nt", "Windows process integration")
class WindowsProcessTreeTests(unittest.TestCase):
    """Run real harmless Python trees; no network, privileges, or media needed."""

    SCRIPT = '''import os, pathlib, signal, subprocess, sys, time
root = pathlib.Path(sys.argv[1])
level = int(sys.argv[2])
signal.signal(signal.SIGBREAK, signal.SIG_IGN)
(root / (str(level) + '.pid')).write_text(str(os.getpid()))
if level < 2:
    subprocess.Popen([sys.executable, __file__, str(root), str(level + 1)])
if level == 1 and (root / 'orphan').exists():
    os._exit(0)
while True:
    (root / (str(level) + '.beat')).write_text(str(time.monotonic_ns()))
    time.sleep(0.04)
'''

    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.directory = Path(self.temporary.name)
        self.script = self.directory / "tree.py"
        self.script.write_text(self.SCRIPT, encoding="utf-8")
        self.tree = None
        self.processes = []

    def tearDown(self):
        if self.tree is not None:
            self.tree.close()
        for process in self.processes:
            try:
                process.kill()
                process.wait(timeout=3)
            except psutil.NoSuchProcess:
                pass
        self.temporary.cleanup()

    def wait_until(self, predicate, timeout=5):
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            if predicate():
                return
            time.sleep(0.03)
        self.fail("Timed out waiting for child process state")

    def start_tree(self):
        self.tree = controls.WindowsProcessTree(
            [sys.executable, str(self.script), str(self.directory), "0"]
        )
        self.wait_until(lambda: all((self.directory / f"{i}.beat").exists() for i in range(3)))
        self.processes = [
            psutil.Process(int((self.directory / f"{i}.pid").read_text()))
            for i in range(3)
        ]
        return self.tree

    def test_pause_resume_twice_covers_children_and_grandchildren(self):
        tree = self.start_tree()
        for _ in range(2):
            self.assertTrue(tree.pause())
            time.sleep(0.12)
            stamps = [(self.directory / f"{i}.beat").stat().st_mtime_ns for i in range(3)]
            time.sleep(0.2)
            self.assertEqual(stamps, [(self.directory / f"{i}.beat").stat().st_mtime_ns for i in range(3)])
            tree.resume()
            self.wait_until(lambda: all(
                (self.directory / f"{i}.beat").stat().st_mtime_ns != stamps[i]
                for i in range(3)
            ))

    def test_cancel_paused_stubborn_tree_is_bounded_and_leaves_no_descendants(self):
        tree = self.start_tree()
        tree.pause()
        start = time.monotonic()
        tree.terminate()
        self.assertLess(time.monotonic() - start, 9)
        self.wait_until(lambda: all(not process.is_running() for process in self.processes))

    def test_closing_job_kills_all_descendants(self):
        tree = self.start_tree()
        tree.close()
        tree.process.wait(timeout=3)
        self.wait_until(lambda: all(not process.is_running() for process in self.processes))

    def test_pause_covers_grandchild_after_intermediate_parent_exits(self):
        (self.directory / "orphan").touch()
        self.tree = controls.WindowsProcessTree(
            [sys.executable, str(self.script), str(self.directory), "0"]
        )
        self.wait_until(lambda: (self.directory / "2.beat").exists())
        self.processes = [
            psutil.Process(int((self.directory / f"{i}.pid").read_text()))
            for i in (0, 2)
        ]
        self.assertTrue(self.tree.pause())
        stamp = (self.directory / "2.beat").stat().st_mtime_ns
        time.sleep(0.2)
        self.assertEqual(stamp, (self.directory / "2.beat").stat().st_mtime_ns)
        self.tree.resume()
        self.wait_until(lambda: (self.directory / "2.beat").stat().st_mtime_ns != stamp)

    def test_unexpected_controller_exit_closes_os_job_handle(self):
        controller_script = self.directory / "controller.py"
        controller_script.write_text(
            "import os, sys, time\n"
            f"sys.path.insert(0, {str(Path(controls.__file__).parent)!r})\n"
            "from download_controls import WindowsProcessTree\n"
            f"tree = WindowsProcessTree([sys.executable, {str(self.script)!r}, {str(self.directory)!r}, '0'])\n"
            f"while not os.path.exists({str(self.directory / '2.beat')!r}): time.sleep(0.02)\n"
            "os._exit(0)\n", encoding="utf-8",
        )
        controller = subprocess.Popen([sys.executable, str(controller_script)])
        try:
            controller.wait(timeout=10)
            pids = [int((self.directory / f"{i}.pid").read_text()) for i in range(3)]
            self.wait_until(lambda: all(not psutil.pid_exists(pid) for pid in pids))
        finally:
            if controller.poll() is None:
                controller.kill()
                controller.wait(timeout=3)


if __name__ == "__main__":
    unittest.main()
