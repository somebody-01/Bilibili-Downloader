# Third-party notices · Windows x64

`b站downloader` v1.0.3 基于 [上游项目](https://github.com/srrrr22rr/bilibili_downloader) v1.3.1。前端沿用 Apache-2.0（见 `LICENSE`），保留[作者原始仓库](https://github.com/srrrr22rr/bilibili_downloader_for_mac)及更早的 [Henryhaohao/Bilibili_video_download](https://github.com/Henryhaohao/Bilibili_video_download) 来源说明。

运行环境和独立媒体工具遵循各自的许可证。`BUILD-MANIFEST.json` 记录 Windows 包的依赖、工具版本与配置、文件 SHA-256。

## yt-dlp

下载与格式查询由独立子进程完成。Windows x64 使用 [yt-dlp 2026.08.19 官方发行版](https://github.com/yt-dlp/yt-dlp/releases/tag/2026.08.19) 的 `yt-dlp.exe`，对应[源码](https://github.com/yt-dlp/yt-dlp/tree/2026.08.19)。

来源与 SHA-256 锁定在 `vendor/tools.json`。官方文件的 SHA-256 为 `66674953fe251b89f4d08c5f0e35e0728679bd67ab3d7d05c0562af101dd3e7a`。

yt-dlp 仓库源码使用 The Unlicense，见 `licenses/yt-dlp-Unlicense.txt`。根据[上游许可说明](https://github.com/yt-dlp/yt-dlp/blob/2026.08.19/README.md#licensing)，PyInstaller 聚合可执行文件含 GPLv3+ 代码，聚合二进制按 GPLv3+ 分发。许可与聚合依赖的声明见 `licenses/yt-dlp-GPL-3.0.txt` 和 `licenses/yt-dlp-THIRD_PARTY_LICENSES.txt`。

## FFmpeg

Windows 通过 [`imageio-ffmpeg 0.6.0`](https://pypi.org/project/imageio-ffmpeg/0.6.0/) 的 x64 wheel 取得媒体二进制，负责合并、MP3 / FLAC 转换及媒体解码。[提供者源码与构建资料](https://github.com/imageio/imageio-ffmpeg/tree/v0.6.0)。Python 包本身为 BSD-2-Clause，FFmpeg 二进制另有许可。

| 平台 | 二进制 / 来源 | 许可声明 |
|---|---|---|
| Windows x64 | `ffmpeg-win-x86_64-v7.1.exe`，`7.1-essentials_build-www.gyan.dev` | 实际 `ffmpeg -L` 声明 GPL version 3 or later。`licenses/FFmpeg-GPL-3.0.txt` |

Windows 原始构建为 [Gyan 7.1 Release](https://github.com/GyanD/codexffmpeg/releases/tag/7.1)，该 Release 指向 [FFmpeg 源码提交 `b08d7969c5`](https://github.com/FFmpeg/FFmpeg/commit/b08d7969c5)，对应 [`n7.1`](https://github.com/FFmpeg/FFmpeg/tree/n7.1)。配置启用 `--enable-gpl`、`--enable-version3`、`--enable-libmp3lame`、`--enable-libx264`、`--enable-libx265` 等。Windows 清单保留实际版本、配置与许可输出。[Gyan 构建说明](https://www.gyan.dev/ffmpeg/builds/#about-these-builds)。

再分发需保留 notices，并满足相应许可的对应源码 / 构建信息等义务。只复制本文件或放一个主页链接不自动代表满足全部要求，参阅 [FFmpeg Legal](https://ffmpeg.org/legal.html) 及提供者资料。

## Python 及 Python 包

构建依赖锁定在 `requirements-build.txt`，实际版本见安装目录中的 `BUILD-MANIFEST.json`。

| 组件 | Windows 构建版本 | 许可证 |
|---|---|---|
| Python | 本地 3.12.14 x64，CI 以实际日志为准 | PSF License |
| PyInstaller | 6.22.3 | GPL-2.0-or-later，带 Bootloader Exception |
| Requests | 2.34.2 | Apache-2.0 |
| urllib3 | 2.8.0 | MIT |
| certifi | 2026.10.19 | MPL-2.0 |
| charset-normalizer | 3.5.2 | MIT |
| idna | 3.20 | BSD-3-Clause |
| imageio-ffmpeg Python 包 | 0.6.0 | BSD-2-Clause。媒体二进制另见上一节 |
| psutil | 7.2.2 | BSD-3-Clause |
| Pillow | 13.0.0 | 图标构建依赖。完整许可见随包文件 |
| qrcode | 8.2 | BSD-3-Clause |
| pypng | 0.20220715.0 | MIT |
| colorama | 0.4.6 | BSD-3-Clause |

Pillow 仅用于构建图标，不进入前端冻结运行时。qrcode 用于 Windows 二维码编码与终端显示，来源为 [python-qrcode](https://github.com/lincolnloop/python-qrcode/tree/v8.2)。[PyPNG](https://gitlab.com/drj11/pypng) 用于纯 Python PNG 输出，避免引入额外图像动态库。网页登录只使用当前 Bilibili 网页的正常扫码流程，不聚合第三方 Bilibili API SDK。Windows 构建还固定了 PyInstaller 及打包工具的间接依赖，详见对应 requirements 与清单，不应由表格推断冻结程序一定包含全部构建包。

`licenses/` 保留上游许可，并随实际构建收集 Python / 分发包附带的许可与版权声明。Python [源码与许可证](https://github.com/python/cpython)。PyInstaller [许可与 bootloader 例外](https://github.com/pyinstaller/pyinstaller/blob/v6.22.3/COPYING.txt)。PyInstaller 例外不改变聚合包中其他组件的许可证。修改版本或来源时，需同步更新本声明、清单、许可和对应源码 / 构建资料。
