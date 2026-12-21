"""Check for a stable Windows installer on interactive launches."""
from __future__ import annotations

import json
import os
import re
import sys
import threading

OWNER_REPO = "somebody-01/Bilibili-Downloader"
LATEST = "/repos/" + OWNER_REPO + "/releases/latest"
RELEASES_URL = "https://github.com/" + OWNER_REPO + "/releases"
DOWNLOAD = RELEASES_URL + "/download/"
UPGRADE_STEPS = (
    "请先等所有下载完成，再退出下载器。\n"
    "打开下载的安装程序，确认原地升级。已下载的文件会保留。"
)
LIMIT = 512 * 1024
VERSION = re.compile(r"(0|[1-9][0-9]{0,8})\.(0|[1-9][0-9]{0,8})\.(0|[1-9][0-9]{0,8})")
_start_lock = threading.Lock()
_started = False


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


def _select(release, current: str):
    if not isinstance(release, dict) or not isinstance(current, str):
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
    filename = f"Bilibili-Downloader-{tag}-Setup-x64.exe"
    expected = f"{DOWNLOAD}{tag}/{filename}"
    for asset in assets:
        if (isinstance(asset, dict) and asset.get("state") == "uploaded"
                and asset.get("name") == filename
                and asset.get("browser_download_url") == expected):
            return tag, expected
    return None


def _prompt(current: str, tag: str, url: str) -> None:
    import ctypes

    message = (
        f"当前版本 v{current}，最新版本 {tag}。\n\n"
        f"{UPGRADE_STEPS}\n\n是否在默认浏览器中下载新版安装包？"
    )
    # Yes / No with No as the default. Only open the verified GitHub URL.
    if ctypes.windll.user32.MessageBoxW(None, message, "B 站下载器 · 发现新版本", 0x10124) == 6:
        os.startfile(url)


def _worker(current: str) -> None:
    try:
        selected = _select(_latest(), current)
        if selected and not sys.is_finalizing():
            _prompt(current, *selected)
    except Exception:
        # A missing network, bad response or unavailable UI must not interrupt the downloader.
        return


def start_update_check(current: str) -> None:
    """Schedule at most one background check per interactive process."""
    global _started
    if (sys.platform != "win32" or not sys.stdin or not sys.stdin.isatty()
            or os.environ.get("BILIBILI_DOWNLOADER_NO_OPEN") == "1"):
        return
    with _start_lock:
        if _started:
            return
        _started = True
    threading.Thread(target=_worker, args=(current,), name="release-check", daemon=True).start()
