#!/usr/bin/env python3
# -*- coding: utf-8 -*-

"""Windows process-tree controls for yt-dlp and FFmpeg."""

from __future__ import annotations

import ctypes
import os
import signal
import subprocess
from ctypes import wintypes
from pathlib import Path
from typing import Callable, NamedTuple, Sequence

import psutil


VIDEO_ONLY_SELECTORS = {
    "1": "bv",
    "2": "bv[height<=2160]",
    "3": "bv[height<=1080]",
    "4": "bv[height<=720]",
    "5": "bv[height<=480]",
}
VIDEO_ONLY_OUTPUT = "%(title).140B [%(id)s].video-only-f%(format_id)s.%(ext)s"


class ProcessResult(NamedTuple):
    returncode: int
    cancelled: bool


def build_video_only_command(
    common_command: Sequence[str],
    url: str,
    quality_key: str,
    playlist_args: Sequence[str],
    output_dir: Path,
) -> list[str]:
    """Build a separate video-only source-track download."""
    try:
        selector = VIDEO_ONLY_SELECTORS[quality_key]
    except KeyError as exc:
        raise ValueError("unknown quality key: {}".format(quality_key)) from exc
    return list(common_command) + [
        "--continue", "--part", "--format", selector,
        "--concurrent-fragments", "4", "--paths", str(output_dir),
        "--output", VIDEO_ONLY_OUTPUT,
        "--no-write-info-json", "--no-write-comments", "--no-mark-watched",
        *playlist_args, "--", url,
    ]


class _IOCounters(ctypes.Structure):
    _fields_ = [(name, ctypes.c_ulonglong) for name in (
        "ReadOperationCount", "WriteOperationCount", "OtherOperationCount",
        "ReadTransferCount", "WriteTransferCount", "OtherTransferCount",
    )]


class _BasicLimitInformation(ctypes.Structure):
    _fields_ = [
        ("PerProcessUserTimeLimit", ctypes.c_longlong),
        ("PerJobUserTimeLimit", ctypes.c_longlong),
        ("LimitFlags", wintypes.DWORD),
        ("MinimumWorkingSetSize", ctypes.c_size_t),
        ("MaximumWorkingSetSize", ctypes.c_size_t),
        ("ActiveProcessLimit", wintypes.DWORD),
        ("Affinity", ctypes.c_size_t),
        ("PriorityClass", wintypes.DWORD),
        ("SchedulingClass", wintypes.DWORD),
    ]


class _ExtendedLimitInformation(ctypes.Structure):
    _fields_ = [
        ("BasicLimitInformation", _BasicLimitInformation),
        ("IoInfo", _IOCounters),
        ("ProcessMemoryLimit", ctypes.c_size_t),
        ("JobMemoryLimit", ctypes.c_size_t),
        ("PeakProcessMemoryUsed", ctypes.c_size_t),
        ("PeakJobMemoryUsed", ctypes.c_size_t),
    ]


class _WindowsJob:
    """Kill descendants when our handle closes, including console close.

    Children inherit job membership, not our handle. The child starts suspended
    and is assigned before it can spawn any untracked descendants.
    """

    def __init__(self):
        if os.name != "nt":
            raise RuntimeError("此版本需要 Windows 10 或更新版本。")
        self._kernel = ctypes.WinDLL("kernel32", use_last_error=True)
        signatures = {
            "CreateJobObjectW": ([ctypes.c_void_p, wintypes.LPCWSTR], wintypes.HANDLE),
            "SetInformationJobObject": ([wintypes.HANDLE, ctypes.c_int, ctypes.c_void_p, wintypes.DWORD], wintypes.BOOL),
            "AssignProcessToJobObject": ([wintypes.HANDLE, wintypes.HANDLE], wintypes.BOOL),
            "QueryInformationJobObject": ([wintypes.HANDLE, ctypes.c_int, ctypes.c_void_p, wintypes.DWORD, ctypes.POINTER(wintypes.DWORD)], wintypes.BOOL),
            "TerminateJobObject": ([wintypes.HANDLE, wintypes.UINT], wintypes.BOOL),
            "OpenProcess": ([wintypes.DWORD, wintypes.BOOL, wintypes.DWORD], wintypes.HANDLE),
            "CloseHandle": ([wintypes.HANDLE], wintypes.BOOL),
        }
        for name, (argtypes, restype) in signatures.items():
            function = getattr(self._kernel, name)
            function.argtypes = argtypes
            function.restype = restype
        self._handle = self._kernel.CreateJobObjectW(None, None)
        if not self._handle:
            raise ctypes.WinError(ctypes.get_last_error())
        limits = _ExtendedLimitInformation()
        limits.BasicLimitInformation.LimitFlags = 0x2000  # KILL_ON_JOB_CLOSE
        if not self._kernel.SetInformationJobObject(
            self._handle, 9, ctypes.byref(limits), ctypes.sizeof(limits)
        ):
            error = ctypes.WinError(ctypes.get_last_error())
            self.close()
            raise error

    def assign(self, pid):
        # SET_QUOTA | TERMINATE are required by AssignProcessToJobObject.
        handle = self._kernel.OpenProcess(0x0100 | 0x0001, False, pid)
        if not handle:
            raise ctypes.WinError(ctypes.get_last_error())
        try:
            if not self._kernel.AssignProcessToJobObject(self._handle, handle):
                raise ctypes.WinError(ctypes.get_last_error())
        finally:
            self._kernel.CloseHandle(handle)

    def terminate(self):
        if self._handle and not self._kernel.TerminateJobObject(self._handle, 130):
            raise ctypes.WinError(ctypes.get_last_error())

    def pids(self):
        """Enumerate membership even when an intermediate parent has exited."""
        size = 4096
        while True:
            buffer = ctypes.create_string_buffer(size)
            if self._kernel.QueryInformationJobObject(self._handle, 3, buffer, size, None):
                count = wintypes.DWORD.from_buffer(buffer, 4).value
                return list((ctypes.c_size_t * count).from_buffer(buffer, 8))
            error = ctypes.get_last_error()
            if error != 234:  # ERROR_MORE_DATA
                raise ctypes.WinError(error)
            size *= 2

    def close(self):
        if self._handle:
            self._kernel.CloseHandle(self._handle)
            self._handle = None


class WindowsProcessTree:
    """Own one isolated console process group and its Windows Job Object."""

    def __init__(self, command, *, popen_factory=subprocess.Popen):
        self.process = None
        self._suspended = []
        self._job = _WindowsJob()
        try:
            self.process = popen_factory(
                list(command),
                stdin=subprocess.DEVNULL,
                creationflags=subprocess.CREATE_NEW_PROCESS_GROUP | 0x00000004,
            )
            self._job.assign(self.process.pid)
            self._root = psutil.Process(self.process.pid)
            self._root.resume()  # CREATE_SUSPENDED: assignment precedes execution.
        except BaseException:
            self._job.close()
            if self.process is not None:
                try:
                    self.process.kill()
                    self.process.wait(timeout=3)
                except (OSError, subprocess.TimeoutExpired):
                    pass
            raise

    def pause(self):
        """Suspend the root first, then all job members including racing spawns."""
        if self.process.poll() is not None:
            return False
        pending = [self._root]
        seen = {self._root.pid}
        try:
            while True:
                for member in pending:
                    try:
                        member.suspend()
                        self._suspended.append(member)
                    except psutil.NoSuchProcess:
                        pass
                pending = []
                for pid in self._job.pids():
                    if pid in seen:
                        continue
                    seen.add(pid)
                    try:
                        pending.append(psutil.Process(pid))
                    except psutil.NoSuchProcess:
                        pass
                if not pending:
                    break
            return bool(self._suspended)
        except BaseException:
            self.resume()
            raise

    def resume(self):
        # Resume children first so a running parent can wait on them normally.
        suspended, self._suspended = self._suspended, []
        errors = []
        for member in reversed(suspended):
            try:
                member.resume()
            except psutil.NoSuchProcess:
                pass
            except psutil.Error as error:
                errors.append(error)
        if errors:
            raise errors[0]

    def terminate(self):
        """Allow yt-dlp a bounded Ctrl+Break cleanup, then kill the whole job."""
        try:
            self.resume()
        except psutil.Error:
            # A process that cannot resume must still be killed by the job.
            pass
        try:
            if self.process.poll() is None:
                try:
                    self.process.send_signal(signal.CTRL_BREAK_EVENT)
                    self.process.wait(timeout=5)
                except (OSError, subprocess.TimeoutExpired, KeyboardInterrupt):
                    pass
        finally:
            # Even if the group leader exits, FFmpeg descendants can remain.
            self._job.terminate()
        try:
            return int(self.process.wait(timeout=3))
        except (subprocess.TimeoutExpired, KeyboardInterrupt):
            return 130

    def close(self):
        self._job.close()
        if self.process is not None:
            try:
                self.process.wait(timeout=3)
            except (subprocess.TimeoutExpired, KeyboardInterrupt):
                pass


def _ask_exit_while_paused(prompt, write):
    write("\n[已暂停] 当前下载进程及其合并子进程均已暂停。")
    while True:
        try:
            answer = prompt(
                "是否退出本次任务？输入 Y 退出；直接回车继续"
                "（保持此提示不操作即持续暂停）："
            ).strip().lower()
        except (EOFError, KeyboardInterrupt):
            return True
        if answer in {"y", "yes"}:
            return True
        if answer in {"", "n", "no"}:
            return False
        write("请输入 Y 退出，或直接回车继续。")


def run_process_with_pause(
    command: Sequence[str],
    *,
    prompt: Callable[[str], str] = input,
    write: Callable[[str], None] = print,
    popen_factory: Callable[..., subprocess.Popen] = subprocess.Popen,
) -> ProcessResult:
    """Ctrl+C pauses the Windows process tree; Enter resumes and Y cancels."""
    tree = WindowsProcessTree(command, popen_factory=popen_factory)
    try:
        while True:
            try:
                return ProcessResult(int(tree.process.wait()), False)
            except KeyboardInterrupt:
                if not tree.pause():
                    return ProcessResult(int(tree.process.wait()), False)
                if _ask_exit_while_paused(prompt, write):
                    return ProcessResult(tree.terminate(), True)
                tree.resume()
                write("[继续] 下载任务已恢复。再次按 Ctrl+C 可暂停。")
    except BaseException:
        tree.terminate()
        raise
    finally:
        # Windows also closes this handle on crash/console-window closure.
        tree.close()
