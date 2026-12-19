#!/usr/bin/env python3

import os
import signal
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

if os.name == "nt":
    raise unittest.SkipTest("POSIX process controls require macOS or another POSIX system")

import download_controls_posix as controls


class FakeProcess:
    def __init__(self, wait_results):
        self.pid = 43210
        self.returncode = None
        self.wait_results = list(wait_results)

    def poll(self):
        return self.returncode

    def wait(self, timeout=None):
        result = self.wait_results.pop(0)
        if isinstance(result, BaseException):
            raise result
        self.returncode = result
        return result


class SidecarCommandTests(unittest.TestCase):
    def test_video_only_matches_selected_quality_and_has_no_audio_selector(self):
        command = controls.build_video_only_command(
            ["yt-dlp"],
            "https://www.bilibili.com/video/BV1cb411V7Lm",
            "4",
            ["--yes-playlist", "--playlist-items", "1,3"],
            Path("/tmp/output"),
        )
        self.assertEqual(
            command[command.index("--format") + 1],
            "bv[height<=720]",
        )
        self.assertIn(".video-only-", command[command.index("--output") + 1])
        self.assertIn("--yes-playlist", command)
        self.assertIn("--playlist-items", command)
        self.assertEqual(command[-2], "--")


class PauseTests(unittest.TestCase):
    def test_control_c_pauses_then_enter_resumes(self):
        process = FakeProcess([KeyboardInterrupt(), 0])
        signals = []
        messages = []

        result = controls.run_process_with_pause(
            ["yt-dlp", "URL"],
            prompt=lambda _: "",
            write=messages.append,
            popen_factory=lambda *args, **kwargs: process,
            signal_group=lambda pid, sig: signals.append((pid, sig)),
        )

        self.assertEqual(result, controls.ProcessResult(0, False))
        self.assertEqual(
            [item[1] for item in signals],
            [signal.SIGSTOP, signal.SIGCONT],
        )
        self.assertTrue(any("[继续]" in message for message in messages))

    def test_paused_job_can_exit_gracefully(self):
        process = FakeProcess([KeyboardInterrupt(), 130])
        signals = []

        result = controls.run_process_with_pause(
            ["yt-dlp", "URL"],
            prompt=lambda _: "y",
            write=lambda _: None,
            popen_factory=lambda *args, **kwargs: process,
            signal_group=lambda pid, sig: signals.append((pid, sig)),
        )

        self.assertTrue(result.cancelled)
        self.assertEqual(
            [item[1] for item in signals],
            [signal.SIGSTOP, signal.SIGCONT, signal.SIGINT],
        )

    def test_eof_while_paused_exits_instead_of_leaving_stopped_process(self):
        process = FakeProcess([KeyboardInterrupt(), 130])
        signals = []

        def eof_prompt(_):
            raise EOFError

        result = controls.run_process_with_pause(
            ["yt-dlp", "URL"],
            prompt=eof_prompt,
            write=lambda _: None,
            popen_factory=lambda *args, **kwargs: process,
            signal_group=lambda pid, sig: signals.append((pid, sig)),
        )

        self.assertTrue(result.cancelled)
        self.assertEqual(
            [item[1] for item in signals],
            [signal.SIGSTOP, signal.SIGCONT, signal.SIGINT],
        )

    def test_stubborn_process_escalates_to_sigkill(self):
        process = FakeProcess(
            [
                subprocess.TimeoutExpired("yt-dlp", 8),
                subprocess.TimeoutExpired("yt-dlp", 3),
                137,
            ]
        )
        signals = []

        returncode = controls.terminate_process_group(
            process,
            paused=False,
            signal_group=lambda pid, sig: signals.append((pid, sig)),
        )

        self.assertEqual(returncode, 137)
        self.assertEqual(
            [item[1] for item in signals],
            [signal.SIGINT, signal.SIGTERM, signal.SIGKILL],
        )


@unittest.skipUnless(sys.platform == "darwin", "macOS process integration")
class MacProcessGroupIntegrationTests(unittest.TestCase):
    """Exercise the real POSIX backend on a harmless three-level Python tree."""

    SCRIPT = '''import os, pathlib, signal, subprocess, sys, time
root = pathlib.Path(sys.argv[1])
level = int(sys.argv[2])
stopping = False
def stop(signum, frame):
    global stopping
    stopping = True
signal.signal(signal.SIGINT, stop)
signal.signal(signal.SIGTERM, stop)
(root / (str(level) + '.pid')).write_text(str(os.getpid()))
child = None
if level < 2:
    child = subprocess.Popen([sys.executable, __file__, str(root), str(level + 1)])
while not stopping and not (root / 'finish').exists():
    (root / (str(level) + '.beat')).write_text(str(time.monotonic_ns()))
    time.sleep(0.04)
if child is not None:
    child.wait(timeout=3)
'''

    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.directory = Path(self.temporary.name)
        self.script = self.directory / "tree.py"
        self.script.write_text(self.SCRIPT, encoding="utf-8")
        self.process = None
        self.paused_stamps = None
        self.expect_resume = False

    def tearDown(self):
        if self.process is not None:
            # A failed assertion must not leave the stopped test tree behind.
            for sig in (signal.SIGCONT, signal.SIGKILL):
                try:
                    os.killpg(self.process.pid, sig)
                except ProcessLookupError:
                    pass
            self.process.wait(timeout=5)
        self.temporary.cleanup()

    def wait_until(self, predicate, timeout=5):
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            if predicate():
                return
            time.sleep(0.03)
        self.fail("Timed out waiting for POSIX process tree state")

    def stamps(self):
        return [(self.directory / f"{i}.beat").stat().st_mtime_ns for i in range(3)]

    def popen_factory(self, command, **kwargs):
        test = self
        process = subprocess.Popen(command, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, **kwargs)
        self.process = process

        class InterruptOnce:
            interrupted = False
            pid = process.pid

            @property
            def returncode(self):
                return process.returncode

            def poll(self):
                return process.poll()

            def wait(self, timeout=None):
                if not self.interrupted:
                    self.interrupted = True
                    test.wait_until(lambda: all((test.directory / f"{i}.beat").exists() for i in range(3)))
                    raise KeyboardInterrupt
                if test.expect_resume:
                    test.wait_until(lambda: all(
                        current != previous
                        for current, previous in zip(test.stamps(), test.paused_stamps)
                    ))
                    (test.directory / "finish").touch()
                return process.wait(timeout=timeout if timeout is not None else 5)

        return InterruptOnce()

    def paused_prompt(self, answer):
        # STOP delivery is asynchronous; let all processes reach stopped state.
        time.sleep(0.12)
        self.paused_stamps = self.stamps()
        time.sleep(0.2)
        self.assertEqual(self.paused_stamps, self.stamps())
        return answer

    def test_real_process_group_pause_and_resume(self):
        self.expect_resume = True
        result = controls.run_process_with_pause(
            [sys.executable, str(self.script), str(self.directory), "0"],
            popen_factory=self.popen_factory,
            prompt=lambda _: self.paused_prompt(""), write=lambda _: None,
        )
        self.assertEqual(result, controls.ProcessResult(0, False))
        self.assertIsNotNone(self.paused_stamps)

    def test_real_paused_process_group_cancel_reaps_descendants(self):
        result = controls.run_process_with_pause(
            [sys.executable, str(self.script), str(self.directory), "0"],
            popen_factory=self.popen_factory,
            prompt=lambda _: self.paused_prompt("y"), write=lambda _: None,
        )
        self.assertTrue(result.cancelled)
        for level in range(3):
            pid = int((self.directory / f"{level}.pid").read_text())
            with self.assertRaises(ProcessLookupError):
                os.kill(pid, 0)


if __name__ == "__main__":
    unittest.main()
