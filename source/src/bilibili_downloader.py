#!/usr/bin/env python3
# -*- coding: utf-8 -*-

"""Launch the Windows downloader."""

from __future__ import annotations

import importlib
import sys


def main() -> int:
    if sys.platform != "win32":
        print("请在 Windows 10 / 11 x64 系统中运行。")
        return 1
    frontend = importlib.import_module("bilibili_ytdlp_windows")
    return frontend.cli()


if __name__ == "__main__":
    sys.exit(main())
