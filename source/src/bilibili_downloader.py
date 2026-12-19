#!/usr/bin/env python3
# -*- coding: utf-8 -*-

"""Launch the native downloader frontend for Windows or macOS."""

from __future__ import annotations

import importlib
import sys


def main() -> int:
    modules = {
        "win32": "bilibili_ytdlp_windows",
        "darwin": "bilibili_ytdlp_macos",
    }
    module_name = modules.get(sys.platform)
    if module_name is None:
        print("此版本支持 Windows 10/11 与 macOS，请在受支持的系统中运行。")
        return 1
    frontend = importlib.import_module(module_name)
    return frontend.cli()


if __name__ == "__main__":
    sys.exit(main())
