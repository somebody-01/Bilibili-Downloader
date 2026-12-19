"""User-approved, browser-only updates for the two interactive downloaders."""
from __future__ import annotations

import json
import os
from pathlib import Path
import re
import sys
import time

OWNER_REPO = "somebody-01/Bilibili-Downloader"
LATEST = "/repos/" + OWNER_REPO + "/releases/latest"
DOWNLOAD = "https://github.com/" + OWNER_REPO + "/releases/download/"
LIMIT = 512 * 1024
VERSION = re.compile(r"(0|[1-9][0-9]{0,8})\.(0|[1-9][0-9]{0,8})\.(0|[1-9][0-9]{0,8})")
SUFFIX = {"win32": "Setup-x64.exe", "darwin": "macOS-arm64.zip"}


def _claim_day(platform: str) -> bool:
    # The marker belongs to the current OS user, not the video or audio cache.
    if platform == "win32":
        base = Path(os.environ.get("LOCALAPPDATA") or Path.home() / "AppData" / "Local")
    else:
        base = Path.home() / "Library" / "Application Support"
    if not base.is_absolute():
        return False
    directory = base / "b站downloader" / "update-checks"
    directory.mkdir(mode=0o700, parents=True, exist_ok=True)
    today = time.strftime("%Y-%m-%d")
    # Atomic exclusion across simultaneous launches. Even a failed GET counts.
    try:
        with (directory / (today + ".checked")).open("xb") as marker:
            marker.write(b"1\n")
            marker.flush()
            os.fsync(marker.fileno())
    except OSError:
        return False
    # Bound the size of the marker folder. Never inspect the downloads folder.
    try:
        old = time.strftime("%Y-%m-%d", time.localtime(time.time() - 32 * 86400))
        for p in directory.glob("????-??-??.checked"):
            if re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}\.checked", p.name) and p.stem < old:
                p.unlink(missing_ok=True)
    except OSError:
        pass
    return True


def _latest():
    # A dedicated HTTPS connection has no browser cookies, .netrc credentials,
    # redirects, Bilibili login data or access to the media download session.
    import http.client
    import ssl
    import certifi
    context = ssl.create_default_context(cafile=certifi.where())
    conn = http.client.HTTPSConnection("api.github.com", timeout=6, context=context)
    try:
        conn.request("GET", LATEST, headers={
            "Accept": "application/vnd.github+json",
            "User-Agent": "Bilibili-Downloader-UpdateCheck",
            "Cache-Control": "no-cache",
        })
        with conn.getresponse() as response:
            if response.status != 200:
                return None
            data = response.read(LIMIT + 1)
            if len(data) > LIMIT:
                return None
            return json.loads(data.decode("utf-8"))
    finally:
        conn.close()


def _select(release, current: str, platform: str):
    if not isinstance(release, dict) or platform not in SUFFIX:
        return None
    if release.get("draft") is not False or release.get("prerelease") is not False:
        return None
    tag = release.get("tag_name")
    if not isinstance(tag, str) or not tag.startswith("v"):
        return None
    new = VERSION.fullmatch(tag[1:])
    old = VERSION.fullmatch(current)
    if not new or not old or tuple(map(int, new.groups())) <= tuple(map(int, old.groups())):
        return None
    assets = release.get("assets")
    if not isinstance(assets, list):
        return None
    filename = f"Bilibili-Downloader-{tag}-{SUFFIX[platform]}"
    expected = f"{DOWNLOAD}{tag}/{filename}"
    for asset in assets:
        if (isinstance(asset, dict) and asset.get("state") == "uploaded"
                and asset.get("name") == filename
                and asset.get("browser_download_url") == expected):
            return tag, expected
    return None


def _prompt(platform: str, current: str, tag: str, url: str) -> None:
    message = f"当前版本 v{current}，最新版本 {tag}。\n\n是否在默认浏览器中下载新版安装包？"
    if platform == "win32":
        import ctypes
        # Yes / No with No as the default. No shell command or downloaded executable.
        if ctypes.windll.user32.MessageBoxW(None, message, "B 站下载器 · 发现新版本", 0x10124) == 6:
            os.startfile(url)
    elif platform == "darwin":
        import subprocess
        script = (
            'on run argv\n'
            '  set choice to display dialog (item 1 of argv) with title "B 站下载器 · 发现新版本" '
            'buttons {"取消", "下载更新"} default button "取消" cancel button "取消" giving up after 60\n'
            '  if not (gave up of choice) and (button returned of choice is "下载更新") then return "download"\n'
            '  return "cancel"\n'
            'end run'
        )
        choice = subprocess.run(
            ["/usr/bin/osascript", "-e", script, message], stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, timeout=70, check=False
        )
        if choice.returncode == 0 and choice.stdout.strip() == b"download":
            subprocess.run(["/usr/bin/open", url], stdin=subprocess.DEVNULL,
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=8, check=False)


def _worker(current: str, platform: str) -> None:
    try:
        if not _claim_day(platform):
            return
        selected = _select(_latest(), current, platform)
        if selected and not sys.is_finalizing():
            _prompt(platform, current, *selected)
    except Exception:
        # A missing network, bad response or unavailable UI must not interrupt the downloader.
        return


def start_update_check(current: str) -> None:
    if (sys.platform not in SUFFIX or not sys.stdin or not sys.stdin.isatty()
            or os.environ.get("BILIBILI_DOWNLOADER_NO_OPEN") == "1"):
        return
    import threading
    threading.Thread(target=_worker, args=(current, sys.platform),
                     name="release-check", daemon=True).start()
