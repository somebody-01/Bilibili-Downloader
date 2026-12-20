# B 站下载器 · 更新日志

[English](#english) · [发布流程](RELEASING.md) · [Release process](RELEASING.md#english)

## [v1.0.2](https://github.com/somebody-01/Bilibili-Downloader/releases/tag/v1.0.2) · 2026-12-21

- Windows 和 Apple 芯片 Mac 每次打开交互菜单时都会在后台检查一次 GitHub 正式版。同一天重新打开也能发现更新。
- 确认后才会打开对应平台的下载链接。命令行辅助任务、登录、下载和缓存处理保持原样。
- 修复 Windows 安装向导在目标文件夹尚未创建时可能提示“无法解析安装路径”的问题。

## [v1.0.1](https://github.com/somebody-01/Bilibili-Downloader/releases/tag/v1.0.1) · 2026-12-20

- 程序启动时每天最多检查一次新版本。发现新版后会先询问，确认后才在浏览器中打开下载链接。
- Windows 和 Mac 都会提示更新，并按平台提供 Windows x64 安装程序或 macOS ARM64 压缩包。

## [v1.0.0](https://github.com/somebody-01/Bilibili-Downloader/releases/tag/v1.0.0) · 2026-12-20 · 首个正式版

早先我陆续写了几个小工具自用。那会儿算是我的“蛮荒时期”，哪里不顺手就改哪里，既没用 Git 管理版本，也没记更新日志。

为了把这些小工具长期保存下来，也方便以后继续维护，我把 **v1.0.0** 定为 B 站下载器的第一个正式版。从这一版起，我用 Git 记录代码改动，并为每个版本写更新日志。

发布 Windows x64 和 Apple 芯片 Mac 两个版本。可以选择分 P 和画质，下载带声音的视频、无声视频或单独的音频。

---

## English

**Bilibili Downloader · Changelog**

### [v1.0.2](https://github.com/somebody-01/Bilibili-Downloader/releases/tag/v1.0.2) · 2026-12-21

- The interactive downloader checks GitHub for a stable release at every launch on Windows and Apple silicon Macs, including repeat launches on the same day.
- Confirm the prompt to open the download for your platform. Command-line helpers, sign-in, downloads and caching are unchanged.
- Fixed a Windows installer error when the selected destination folder did not yet exist.

### [v1.0.1](https://github.com/somebody-01/Bilibili-Downloader/releases/tag/v1.0.1) · 2026-12-20

- The app checks for updates at startup at most once a day. When a newer version is available, it asks before opening the download link in your browser.
- The prompt offers the Windows x64 installer or the macOS ARM64 archive to match your platform.

### [v1.0.0](https://github.com/somebody-01/Bilibili-Downloader/releases/tag/v1.0.0) · 2026-12-20 · First official release

I think of those early days as my “Wild West” phase. I wrote a few small tools for myself and tweaked them as I went. I didn’t use Git or keep a changelog.

I wanted to keep these tools around and make them easier to maintain. I chose **v1.0.0** as the first official release of Bilibili Downloader. From this version on, I track changes in Git and write release notes for each version.

Released for Windows x64 and Apple silicon Macs. Choose an episode and quality, then download video with sound, silent video or audio only.
