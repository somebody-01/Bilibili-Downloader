#!/usr/bin/env python3
# -*- coding: utf-8 -*-

"""Select native process controls without importing another platform's APIs."""

import os

if os.name == "nt":
    from download_controls_windows import (
        ProcessResult,
        VIDEO_ONLY_OUTPUT,
        VIDEO_ONLY_SELECTORS,
        WindowsProcessTree,
        build_video_only_command,
        run_process_with_pause,
    )
else:
    from download_controls_posix import (
        ProcessResult,
        VIDEO_ONLY_OUTPUT,
        VIDEO_ONLY_SELECTORS,
        build_video_only_command,
        run_process_with_pause,
        terminate_process_group,
    )
