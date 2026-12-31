# B 站下载器 · 更新日志

[English](#english) · [发布流程](RELEASING.md) · [Release process](RELEASING.md#english)

## [v1.0.4](https://github.com/somebody-01/Bilibili-Downloader/releases/tag/v1.0.4) · 2026-12-31

- Windows 安装向导支持从 v1.0.0 至 v1.0.3 直接升级到 v1.0.4。等所有下载完成，退出下载器，再运行新版安装程序。无需卸载或安装中间版本。
- 向导显示实际安装的版本，并按该版的文件清单核对程序。确认升级后，沿用原目录和安装范围，保留下载文件、个人设置及现有快捷方式。
- 修复从旧版升级后再卸载时，部分未修改的快捷方式可能残留的问题。卸载仍会保留用户改动过的快捷方式。

## [v1.0.3](https://github.com/somebody-01/Bilibili-Downloader/releases/tag/v1.0.3) · 2026-12-22

- 本版仅提供 Windows x64 安装程序。等所有下载完成并退出下载器后，运行安装程序，确认后即可从 v1.0.2 原地升级。
- 向导沿用原安装目录和安装范围，保留已下载的文件以及桌面和开始菜单中的快捷方式。升级成功后，向导只清理旧版安装时写入、新版不再需要的文件。如果升级失败，向导会尝试恢复旧版。
- 每次打开交互菜单仍会在后台检查新版。确认提示后，浏览器才会打开下载链接，安装程序需自行运行。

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

### [v1.0.4](https://github.com/somebody-01/Bilibili-Downloader/releases/tag/v1.0.4) · 2026-12-31

- The Windows setup wizard can upgrade v1.0.0 through v1.0.3 directly to v1.0.4. Wait for all downloads to finish, close the downloader and run the new installer. You can skip intermediate releases without uninstalling.
- Setup shows the installed version and checks its files against the matching inventory. After you confirm, setup keeps the installation folder and scope, downloads, preferences and existing shortcuts.
- Fixed an issue where uninstalling after an upgrade could leave unchanged shortcuts behind. The uninstaller still keeps shortcuts you modified.

### [v1.0.3](https://github.com/somebody-01/Bilibili-Downloader/releases/tag/v1.0.3) · 2026-12-22

- This release is available for Windows x64 only. Once all downloads finish, close the downloader and run the installer to review and confirm an in-place upgrade from v1.0.2.
- Setup keeps your downloads, installation folder, installation scope and shortcuts on the desktop and Start menu. After a successful upgrade, setup removes only obsolete files installed by the previous version. If the upgrade fails, it tries to restore the previous version.
- The interactive menu still checks for updates in the background at each launch. The download opens in your browser only after you confirm. You run the installer yourself.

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
