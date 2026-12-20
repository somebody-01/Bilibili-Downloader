# B 站下载器 · 版本发布流程

[English](#english) · [更新日志](CHANGELOG.md) · [版本标签](https://github.com/somebody-01/Bilibili-Downloader/tags) · [发布记录](https://github.com/somebody-01/Bilibili-Downloader/releases)

1. **更新中英文日志。** 在仓库根目录的 [CHANGELOG.md](CHANGELOG.md) 中分别写好中文和英文条目。两处使用相同的版本号、发布日期和发布页链接，版本号沿用 `v主版本.次版本.修订号` 格式。
2. **提交对应版本的代码。** 核对程序和安装包的版本号，把本次代码改动与更新日志一起提交到 `main`，记下发布提交的完整编号。
3. **按提交日期创建附注标签。** 让新标签直接指向这次发布提交。标签时间取该提交的提交者时间，精确到秒并保留原始时区。
4. **自动提取中英文更新说明。** 创建标签时，用本地发布工具从发布提交的 `CHANGELOG.md` 中按版本号自动提取两种语言的正文。预览并确认内容齐全、只包含本版改动后，将其写入标签附注，并据此编写 GitHub 发布说明。
5. **同步到 GitHub 并核对发布内容。** 推送 `main` 和本次标签，在 [GitHub Releases](https://github.com/somebody-01/Bilibili-Downloader/releases) 发布对应版本。确认标签对象类型为 `tag`，指向第 2 步的提交，核对时间和中英文说明。逐项检查 Windows x64 安装程序、macOS ARM64 压缩包、完整离线包和 SHA-256 校验文件，确认下载链接有效、文件校验值一致。

## English

**Bilibili Downloader · Release process**

[中文](RELEASING.md) · [Changelog](CHANGELOG.md#english) · [Tags](https://github.com/somebody-01/Bilibili-Downloader/tags) · [Releases](https://github.com/somebody-01/Bilibili-Downloader/releases)

1. **Update the bilingual changelog.** Add Chinese and English entries to the root [CHANGELOG.md](CHANGELOG.md#english). Use the same `vMAJOR.MINOR.PATCH` version, release date and release link in both sections.
2. **Commit the release.** Check the version in the application and installer. Commit the code and changelog together on `main` and record the full release commit ID.
3. **Create an annotated tag using the commit date.** Point the tag directly at that release commit. Use its committer timestamp as the tagger timestamp, preserving the original time zone and seconds.
4. **Extract the bilingual release notes automatically.** When creating the tag, use the local release tool to extract the matching Chinese and English entries from `CHANGELOG.md` at the release commit. Check the preview for missing translations or text from other versions. Use the verified text for the tag annotation and as the basis for the GitHub release notes.
5. **Push to GitHub and verify the release.** Push `main` and the new tag, then publish the version on [GitHub Releases](https://github.com/somebody-01/Bilibili-Downloader/releases). Confirm the tag object has type `tag` and points to the commit from step 2. Check its timestamp and both languages. Verify the links for the Windows x64 installer, macOS ARM64 archive, full package and SHA-256 checksums, then compare the downloaded files with the published checksums.
