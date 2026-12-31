# B 站下载器 · 版本发布流程

[English](#english) · [更新日志](CHANGELOG.md) · [版本标签](https://github.com/somebody-01/Bilibili-Downloader/tags) · [发布记录](https://github.com/somebody-01/Bilibili-Downloader/releases)

### 保留跨版本升级路径

更新本版日志和版本号后，在隔离的 Windows 环境中准备升级清单。使用 Python 3.11 或更高版本和 7-Zip。若 7-Zip 安装在其他位置，请给登记命令加上 `--seven` 并指定 `7z.exe` 的完整路径。

下载上一正式版的 Windows x64 安装程序和 `SHA256SUMS.txt`，放在仓库旁以版本号命名的文件夹中。从仓库根目录运行以下命令。示例为 v1.0.4 登记 v1.0.3，以后请将 `$version` 改为当时的上一正式版。

```powershell
$version = 'v1.0.3'
$folder = Join-Path '..' $version
$name = "Bilibili-Downloader-$version-Setup-x64.exe"
$setup = Join-Path $folder $name
$lines = @(Get-Content -LiteralPath (Join-Path $folder 'SHA256SUMS.txt') | Where-Object { $_.EndsWith("  $name") })
if ($lines.Count -ne 1) { throw "Expected one checksum for $name" }
$hash = ($lines[0] -split '  ')[0]
python -I -B installer/register_upgrade.py --version $version --setup $setup --sha256 $hash
if ($LASTEXITCODE) { throw 'Registration failed' }
python -I -B installer/test_upgrade.py -v
if ($LASTEXITCODE) { throw 'Inventory tests failed' }
```

`installer/previous.json` 是固定的 v1.0.2 基线。保留它和 `installer/upgrade-history.json` 中所有旧条目，将新增清单随代码一起提交。打包后，分别用上一版和至少一个更早的版本直接升级，核对向导显示的实际旧版本、原目录和安装范围。检查用户文件、设置和快捷方式是否保留。取消升级后核对原安装，模拟升级中途失败后检查旧版文件和注册信息是否恢复。

### 发布步骤

1. **更新中英文日志。** 在仓库根目录的 [CHANGELOG.md](CHANGELOG.md) 中分别写好中文和英文条目。两处使用相同的版本号、发布日期和发布页链接，版本号沿用 `v主版本.次版本.修订号` 格式。
2. **核对安装程序并提交。** 检查程序版本、安装包名称和中英文 README 的下载链接。验证全新安装、从上一版确认升级、取消升级和升级失败后的恢复。等待下载结束并退出程序，检查升级后已下载的文件是否保留。把代码和日志一起提交到 `main`，记下发布提交的完整编号。
3. **预览标签附注。** 用本地发布工具从发布提交的 `CHANGELOG.md` 中按版本号提取中英文说明。核对预览，确保两种语言都齐全，且只包含本版改动。
4. **创建附注标签。** 用核对过的中英文日志作为标签附注和 GitHub 发布说明。让标签直接指向第 2 步的发布提交。标签时间取该提交的提交者时间，精确到秒并保留原始时区。
5. **同步到 GitHub 并核对发布内容。** 仅推送已获授权的 `main` 更新和本次标签，在 [GitHub Releases](https://github.com/somebody-01/Bilibili-Downloader/releases) 发布对应版本。确认标签对象类型为 `tag`，指向第 2 步的提交，核对时间和中英文说明。逐项检查 Windows x64 安装程序、完整离线包和 SHA-256 校验文件，确认下载链接有效、文件校验值一致。

## English

**Bilibili Downloader · Release process**

[中文](RELEASING.md) · [Changelog](CHANGELOG.md#english) · [Tags](https://github.com/somebody-01/Bilibili-Downloader/tags) · [Releases](https://github.com/somebody-01/Bilibili-Downloader/releases)

### Preserve upgrades from earlier releases

After updating the changelog and version, use an isolated Windows environment with Python 3.11 or later and 7-Zip. If 7-Zip is outside its default folder, pass `--seven` with the full path to `7z.exe` when registering the installer.

Download the previous stable Windows x64 installer and its `SHA256SUMS.txt` to a folder named after that version alongside the repository. Run the [PowerShell example above](#保留跨版本升级路径) from the repository root. It registers v1.0.3 for the v1.0.4 release. For future builds, set `$version` to the previous stable release.

Keep `installer/previous.json` as the fixed v1.0.2 baseline and retain all existing entries in `installer/upgrade-history.json`. Commit the new inventory with the code. Test direct upgrades from the previous release and at least one older release. Check the original version, folder and scope in the wizard and verify that user files, preferences and shortcuts survive. Cancel once and check the original installation. Simulate a failure midway through an upgrade and verify that rollback restores the old files and registration.

### Release steps

1. **Update the bilingual changelog.** Add Chinese and English entries to the root [CHANGELOG.md](CHANGELOG.md#english). Use the same `vMAJOR.MINOR.PATCH` version, release date and release link in both sections.
2. **Check setup and commit the release.** Verify the app version, installer filename and download links in both READMEs. Test a fresh install, an upgrade from the previous version, cancellation and recovery after a failed upgrade. Wait for downloads to finish and exit the app. Verify that existing downloads survive the upgrade. Commit the code and changelog together on `main` and record the full release commit ID.
3. **Preview the tag annotation.** Use the local release tool to extract the Chinese and English entries for this version from `CHANGELOG.md` at the release commit. Verify that both languages are present and only this version's changes appear.
4. **Create an annotated tag.** Use the verified text for both the tag annotation and the GitHub release notes. Point the tag directly at the commit from step 2. Use its committer timestamp as the tagger timestamp, preserving the original time zone and seconds.
5. **Push to GitHub and verify the release.** Push only the authorized update to `main` and the new tag, then publish the version on [GitHub Releases](https://github.com/somebody-01/Bilibili-Downloader/releases). Confirm the tag object has type `tag` and points to the commit from step 2. Check its timestamp and both languages. Verify the links for the Windows x64 installer, full package and SHA-256 checksums, then compare the downloaded files with the published checksums.
