# Third-party notices · Windows / macOS

`b站downloader` 本地版 v1.0.2 基于上游 v1.3.1。上游在同一仓库维护 Windows x64 与 macOS Apple Silicon arm64 分发包。前端保留 Apache-2.0（见 `LICENSE`），直接来源为作者的 [原 Mac 仓库](https://github.com/srrrr22rr/bilibili_downloader_for_mac)，更早来源为 [Henryhaohao/Bilibili_video_download](https://github.com/Henryhaohao/Bilibili_video_download)。统一仓库保留上游许可与来源说明。

运行环境和独立媒体工具继续遵循各自许可证。**两个平台的组件、二进制和哈希不同，不能混用。** Windows 包的精确依赖、工具输出及文件哈希记录在 `BUILD-MANIFEST.json`；Mac 构建结果记录在 App 内 `Contents/Resources/BUILD-MANIFEST.json`。上游构建记录见 [Apple Silicon CI 日志](https://github.com/srrrr22rr/bilibili_downloader/actions/runs/39409046290/job/118581980999)。

## yt-dlp

| 平台 | 锁定版本与发行文件 | 对应源码 |
|---|---|---|
| Windows x64 | 2026.08.19，官方 `yt-dlp.exe` | [2026.08.19](https://github.com/yt-dlp/yt-dlp/tree/2026.08.19) |
| macOS arm64 | 2026.07.04，官方 `yt-dlp_macos` universal2，按构建流程提取 arm64 | [2026.07.04](https://github.com/yt-dlp/yt-dlp/tree/2026.07.04) |

下载与格式查询由独立子进程完成。yt-dlp 仓库源码使用 The Unlicense，见 `licenses/yt-dlp-Unlicense.txt`；但[上游 Licensing 说明](https://github.com/yt-dlp/yt-dlp/blob/2026.08.19/README.md#licensing)明确：PyInstaller 聚合可执行文件含 GPLv3+ 代码，聚合二进制按 GPLv3+ 分发。不能只将整个官方 exe / macOS standalone 标为 Unlicense。

原始发行文件的锁定 SHA-256：

```text
Windows yt-dlp.exe 2026.08.19:
66674953fe251b89f4d08c5f0e35e0728679bd67ab3d7d05c0562af101dd3e7a

macOS yt-dlp_macos 2026.07.04（提取 arm64 前）:
498bd0dae17855c599d371d68ec5bafc439a9d8640e838be25c765a9792f261b
```

Windows 来源与哈希另见 `vendor/tools.json`，Mac 对应 `vendor/yt-dlp.sha256`。原始文件校验值不等于 arm64 提取后二进制的哈希。发行详情：[Windows 使用的 Release](https://github.com/yt-dlp/yt-dlp/releases/tag/2026.08.19)、[Mac 使用的 Release](https://github.com/yt-dlp/yt-dlp/releases/tag/2026.07.04)。聚合依赖见相应版本的 `THIRD_PARTY_LICENSES.txt` 和随包 `licenses/`；GPL-3.0 许可原文保存在 `licenses/yt-dlp-GPL-3.0.txt`。

## FFmpeg

两个平台均通过 [`imageio-ffmpeg 0.6.0`](https://pypi.org/project/imageio-ffmpeg/0.6.0/) 的对应 wheel 取得媒体二进制，负责合并、MP3 / FLAC 转换及媒体解码。[提供者源码与构建资料](https://github.com/imageio/imageio-ffmpeg/tree/v0.6.0)。Python 包本身为 BSD-2-Clause，FFmpeg 二进制另有许可。

| 平台 | 二进制 / 来源 | 许可声明 |
|---|---|---|
| Windows x64 | `ffmpeg-win-x86_64-v7.1.exe`，`7.1-essentials_build-www.gyan.dev` | 实际 `ffmpeg -L` 声明 GPL version 3 or later；`licenses/FFmpeg-GPL-3.0.txt` |
| macOS arm64 | 上游固定为 FFmpeg 7.1 arm64，imageio-ffmpeg macOS arm64 wheel | 上游二进制记录为 GPL version 2 or later；`licenses/FFmpeg-GPL-2.0.txt`；本次以 CI 的 `ffmpeg -L` 为准 |

Windows 原始构建为 [Gyan 7.1 Release](https://github.com/GyanD/codexffmpeg/releases/tag/7.1)，该 Release 指向 [FFmpeg 源码提交 `b08d7969c5`](https://github.com/FFmpeg/FFmpeg/commit/b08d7969c5)，对应 [`n7.1`](https://github.com/FFmpeg/FFmpeg/tree/n7.1)。配置启用 `--enable-gpl`、`--enable-version3`、`--enable-libmp3lame`、`--enable-libx264`、`--enable-libx265` 等；Windows 清单保留实际版本、配置与许可输出。[Gyan 构建说明](https://www.gyan.dev/ffmpeg/builds/#about-these-builds)。

Mac 上游二进制的记录包括 `--enable-gpl`、`--enable-libmp3lame`、`--enable-libx264` 和 `--enable-libx265`。对应 FFmpeg 源码为 [`n7.1`](https://github.com/FFmpeg/FFmpeg/tree/n7.1)，具体构建与最终许可应以本次包内工具输出核对。

再分发需保留 notices，并满足相应许可的对应源码 / 构建信息等义务。只复制本文件或放一个主页链接不自动代表满足全部要求，参阅 [FFmpeg Legal](https://ffmpeg.org/legal.html) 及提供者资料。两个平台的 GPL 文本互不替代。

## Python 及 Python 包

平台版本分别锁定在 `requirements-build.txt`（Windows）和 `requirements-build-macos.txt`（Mac）。

| 组件 | Windows 构建锁定 | Mac 构建锁定 | 许可证 |
|---|---|---|---|
| Python | 本地 3.12.14 x64，CI 以实际日志为准 | 3.12.10 arm64 | PSF License |
| PyInstaller | 6.22.3 | 6.21.0 | GPL-2.0-or-later，带 Bootloader Exception |
| Requests | 2.34.2 | 2.31.0 | Apache-2.0 |
| urllib3 | 2.8.0 | 1.26.20 | MIT |
| certifi | 2026.10.19 | 2026.7.22 | MPL-2.0 |
| charset-normalizer | 3.5.2 | 3.4.9 | MIT |
| idna | 3.20 | 3.18 | BSD-3-Clause |
| imageio-ffmpeg Python 包 | 0.6.0 | 0.6.0 | BSD-2-Clause；媒体二进制另见上一节 |
| psutil | 7.2.2 | 不用于 POSIX 任务控制 | BSD-3-Clause |
| Pillow | 13.0.0 | 11.3.0 | 图标构建依赖；完整许可见随包文件 |
| qrcode | 8.2 | 8.2 | BSD-3-Clause |
| pypng | 0.20220715.0 | 0.20220715.0 | MIT |
| colorama | 0.4.6 | 不使用 | BSD-3-Clause |

Pillow 仅用于构建图标，不进入前端冻结运行时。qrcode 用于 Windows 二维码编码与终端显示，来源为 [python-qrcode](https://github.com/lincolnloop/python-qrcode/tree/v8.2)；[PyPNG](https://gitlab.com/drj11/pypng) 用于纯 Python PNG 输出，避免引入额外图像动态库。Mac 保留原浏览器登录；Mac 构建环境中的 qrcode / PyPNG 只用于隔离测试，不加入 Mac App 运行时。网页登录只使用当前 Bilibili 网页的正常扫码流程，不聚合第三方 Bilibili API SDK。Windows 构建还固定了 PyInstaller 及打包工具的间接依赖，详见对应 requirements 与清单，不应由表格推断冻结程序一定包含全部构建包。

`licenses/` 保留上游许可，并随实际构建收集 Python / 分发包附带的许可与版权声明。Python [源码与许可证](https://github.com/python/cpython)；PyInstaller [许可与 bootloader 例外](https://github.com/pyinstaller/pyinstaller/blob/v6.22.3/COPYING.txt)。PyInstaller 例外不改变聚合包中其他组件的许可证。修改版本或来源时，需同步更新本声明、清单、许可和对应源码 / 构建资料。
