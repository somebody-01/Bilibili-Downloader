#!/usr/bin/env python3
# -*- coding: utf-8 -*-

"""Resolve trusted FFmpeg in macOS/Windows source and frozen builds."""

import os
import shutil
import sys
from pathlib import Path


def _is_executable(path):
    return path and Path(path).is_file() and os.access(path, os.X_OK)


def configure_ffmpeg():
    """Return FFmpeg's absolute path and configure the audio libraries.

    Frozen builds only accept their bundled executable. Source users can
    provide an explicit executable, install FFmpeg on PATH, or use the pinned
    imageio-ffmpeg dependency (which ships an executable in its wheel).
    """
    frozen = bool(getattr(sys, "frozen", False))
    source_root = Path(__file__).resolve().parent
    resource_root = Path(getattr(sys, "_MEIPASS", source_root))
    executable_name = "ffmpeg.exe" if os.name == "nt" else "ffmpeg"
    bundled_path = resource_root / "bin" / executable_name

    if frozen:
        candidates = [bundled_path]
    else:
        candidates = [
            os.environ.get("BILIBILI_DOWNLOADER_FFMPEG"),
            bundled_path,
            source_root.parent / "bin" / executable_name,
            shutil.which("ffmpeg"),
        ]
        if os.name != "nt":
            candidates.extend([
                "/opt/homebrew/bin/ffmpeg",
                "/usr/local/bin/ffmpeg",
                os.path.expanduser("~/.local/bin/ffmpeg"),
            ])

    ffmpeg_path = next((str(Path(p).resolve()) for p in candidates if _is_executable(p)), None)
    if not ffmpeg_path and not frozen:
        try:
            import imageio_ffmpeg

            # A packaged build must never resolve FFmpeg from the user's PATH.
            candidate = imageio_ffmpeg.get_ffmpeg_exe()
            if _is_executable(candidate):
                ffmpeg_path = str(Path(candidate).resolve())
        except (ImportError, RuntimeError, OSError):
            pass

    if not ffmpeg_path:
        if frozen:
            raise RuntimeError(
                "应用包内缺少可执行的 FFmpeg。请重新下载完整发布包并完整解压后运行。"
            )
        raise RuntimeError(
            "找不到 FFmpeg。请安装 requirements-build.txt 中的依赖，"
            "或将 FFmpeg 加入 PATH，也可设置 BILIBILI_DOWNLOADER_FFMPEG 为其完整路径。"
        )

    os.environ["FFMPEG_BINARY"] = ffmpeg_path
    os.environ["IMAGEIO_FFMPEG_EXE"] = ffmpeg_path
    return ffmpeg_path
