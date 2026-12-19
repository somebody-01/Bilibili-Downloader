"""Official Bilibili web QR login, limited to one temporary download session.

The generate/poll flow follows the official passport login page. This module
does not inspect browsers, accept passwords, or retain a remembered login.
"""

from __future__ import annotations

import copy
import http.cookiejar
import io
import math
import os
from pathlib import Path
import re
import tempfile
import time
from urllib.parse import urlsplit

import requests


GENERATE_URL = "https://passport.bilibili.com/x/passport-login/web/qrcode/generate"
POLL_URL = "https://passport.bilibili.com/x/passport-login/web/qrcode/poll"
NAV_URL = "https://api.bilibili.com/x/web-interface/nav"
QR_HOSTS = {"account.bilibili.com", "passport.bilibili.com"}
PNG_HEADER = b"\x89PNG\r\n\x1a\n"


class WebLoginError(RuntimeError):
    """A safe, user-facing error that contains no server response or keys."""


class WebLoginCancelled(WebLoginError):
    """The user cancelled the current QR login."""


def _allowed_domain(domain):
    if not isinstance(domain, str):
        return False
    host = domain[1:] if domain.startswith(".") else domain
    return len(host) <= 253 and re.fullmatch(
        r"(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)*bilibili\.com",
        host.lower(),
    ) is not None


class _CookiePolicy(http.cookiejar.DefaultCookiePolicy):
    def set_ok(self, cookie, request):
        return _allowed_domain(cookie.domain) and super().set_ok(cookie, request)

    def return_ok(self, cookie, request):
        return _allowed_domain(cookie.domain) and super().return_ok(cookie, request)


class _NoPasswordAuth:
    def __call__(self, request):
        # An explicit auth object prevents requests from loading .netrc while
        # preserving normal HTTPS proxy configuration from the environment.
        return request


def _qr_code(text):
    import qrcode

    qr = qrcode.QRCode(box_size=8, border=4)
    qr.add_data(text)
    qr.make(fit=True)
    return qr


def _save_png(qr, stream):
    from qrcode.image.pure import PyPNGImage

    qr.make_image(image_factory=PyPNGImage).save(stream)


def qr_runtime_self_check():
    """Check bundled pure-Python QR/PNG support offline, entirely in memory."""
    try:
        buffer = io.BytesIO()
        _save_png(_qr_code("bilibili-downloader-runtime-check"), buffer)
        return buffer.getvalue().startswith(PNG_HEADER) and buffer.tell() > len(PNG_HEADER)
    except Exception:
        return False


def _render_qr(url, path, write):
    qr = _qr_code(url)
    with path.open("wb") as stream:
        _save_png(qr, stream)
    os.chmod(path, 0o600)
    terminal = io.StringIO()
    qr.print_ascii(out=terminal, invert=True)
    write(terminal.getvalue())


class WebQrLoginSession:
    """Own the QR image and temporary Netscape cookie file until close().

    ``show_qr`` receives only a local PNG path. The returned cookie file must
    remain inside this context for the full lifetime of all yt-dlp subprocesses.
    Dependencies are injectable for isolated tests; production uses requests,
    the monotonic clock, and ordinary sleep.
    """

    def __init__(self, *, timeout=180, poll_interval=2, session_factory=None,
                 clock=None, sleep=None):
        if not math.isfinite(timeout) or timeout <= 0:
            raise ValueError("timeout must be a positive finite number")
        if not math.isfinite(poll_interval) or poll_interval <= 0:
            raise ValueError("poll_interval must be a positive finite number")
        self.timeout = timeout
        self.poll_interval = poll_interval
        self._session_factory = session_factory or requests.Session
        self._clock = clock or time.monotonic
        self._sleep = sleep or time.sleep
        self._http = None
        self._temporary = None
        self._cookie_path = None
        self._write = print
        self._started = False
        self._closed = False

    def __enter__(self):
        if self._closed:
            raise WebLoginError("此扫码登录会话已关闭，请重新开始。")
        return self

    def __exit__(self, exc_type, exc, traceback):
        self.close()
        return False

    def _clear_http(self):
        session, self._http = self._http, None
        if session is not None:
            try:
                session.cookies.clear()
            finally:
                session.close()

    def close(self):
        """Erase temporary credentials and QR image; safe to call repeatedly."""
        http_failed = False
        try:
            self._clear_http()
        except Exception:
            http_failed = True
        finally:
            # Remove credentials before touching the PNG: Windows image
            # viewers may keep login.png locked while a download is running.
            if self._cookie_path is not None:
                try:
                    self._cookie_path.unlink(missing_ok=True)
                except OSError:
                    raise WebLoginError("临时登录凭据清理失败，请关闭下载任务后重试。") from None
                self._cookie_path = None
            if self._temporary is not None:
                try:
                    self._temporary.cleanup()
                except OSError:
                    try:
                        self._write("[提示] 临时登录凭据已清理；二维码图片仍被占用，请关闭预览窗口。")
                    except Exception:
                        pass
                else:
                    self._temporary = None
            self._closed = True
        if http_failed:
            raise WebLoginError("临时网页登录会话清理失败，请重新开始。") from None

    def _restrict_cookies(self):
        for cookie in list(self._http.cookies):
            if not _allowed_domain(cookie.domain):
                self._http.cookies.clear(cookie.domain, cookie.path, cookie.name)

    def _json(self, url, deadline, **params):
        remaining = deadline - self._clock()
        if remaining <= 0:
            raise WebLoginError("扫码登录已超时，请重新开始。")
        self._restrict_cookies()
        response = self._http.get(
            url, params=params, timeout=(min(10, remaining), min(20, remaining)),
            allow_redirects=False,
        )
        try:
            if response.status_code != 200:
                raise WebLoginError("网页登录服务暂不可用，请稍后重试。")
            payload = response.json()
        finally:
            response.close()
        self._restrict_cookies()
        if not isinstance(payload, dict) or payload.get("code") != 0 or not isinstance(payload.get("data"), dict):
            raise WebLoginError("网页登录服务返回异常，请稍后重试。")
        if self._clock() >= deadline:
            raise WebLoginError("扫码登录已超时，请重新开始。")
        return payload["data"]

    def _save_cookies(self, path):
        self._restrict_cookies()
        jar = http.cookiejar.MozillaCookieJar(str(path))
        for cookie in self._http.cookies:
            if cookie.is_expired():
                continue
            for value in (cookie.domain, cookie.path, cookie.name, cookie.value or ""):
                if not isinstance(value, str) or any(char in value for char in "\r\n\t"):
                    raise WebLoginError("网页登录凭据格式异常，请重新扫码。")
            jar.set_cookie(copy.copy(cookie))
        if not any(cookie.name == "SESSDATA" and cookie.value for cookie in jar):
            raise WebLoginError("未取得有效的网页登录凭据，请重新扫码。")
        jar.save(ignore_discard=True, ignore_expires=False)
        os.chmod(path, 0o600)

    def login(self, *, write=print, show_qr=None):
        """Scan with the official mobile app; return a verified temporary Path."""
        if self._started or self._closed:
            raise WebLoginError("此扫码登录会话已使用，请重新开始。")
        self._started = True
        self._write = write
        deadline = self._clock() + self.timeout
        try:
            self._temporary = tempfile.TemporaryDirectory(prefix="bilibili-web-login-")
            directory = Path(self._temporary.name)
            qr_path = directory / "login.png"
            cookie_path = directory / "session.cookies"
            self._cookie_path = cookie_path
            self._http = self._session_factory()
            self._http.auth = _NoPasswordAuth()
            self._http.headers.update({
                "User-Agent": "Mozilla/5.0", "Referer": "https://www.bilibili.com/",
            })
            self._http.cookies.set_policy(_CookiePolicy())
            generated = self._json(GENERATE_URL, deadline)
            url, key = generated.get("url"), generated.get("qrcode_key")
            if not isinstance(url, str) or not isinstance(key, str) or not key:
                raise WebLoginError("二维码生成失败，请重新开始。")
            try:
                parsed = urlsplit(url)
                trusted = (
                    parsed.scheme == "https" and parsed.hostname in QR_HOSTS
                    and parsed.port in (None, 443) and not parsed.username and not parsed.password
                )
            except ValueError:
                trusted = False
            if not trusted:
                raise WebLoginError("二维码地址不是受信任的哔哩哔哩网页登录地址，已停止。")
            write("\n请使用哔哩哔哩手机客户端扫码，并在手机上确认网页登录。")
            write("二维码约 3 分钟内有效；按 Ctrl+C 取消。仅用于本次下载，不记住登录。")
            _render_qr(url, qr_path, write)
            if show_qr is not None:
                show_qr(qr_path)
            last_status = None
            while True:
                status = self._json(POLL_URL, deadline, qrcode_key=key)
                code = status.get("code")
                if code == 0:
                    break
                if code == 86038:
                    raise WebLoginError("二维码已失效，请重新开始扫码登录。")
                if code not in (86101, 86090):
                    raise WebLoginError("扫码登录状态异常，请重新开始。")
                if code != last_status:
                    write("等待手机扫码……" if code == 86101 else "扫码成功，请在手机上确认登录。")
                    last_status = code
                remaining = deadline - self._clock()
                if remaining <= 0:
                    raise WebLoginError("扫码登录已超时，请重新开始。")
                self._sleep(min(self.poll_interval, remaining))
            if self._json(NAV_URL, deadline).get("isLogin") is not True:
                raise WebLoginError("网页尚未确认登录成功，请重新扫码。")
            self._save_cookies(cookie_path)
            self._clear_http()
            write("网页登录已确认；临时登录态将在本次任务结束后清理。")
            return cookie_path
        except (KeyboardInterrupt, EOFError):
            self.close()
            raise WebLoginCancelled("已取消扫码登录。") from None
        except WebLoginError:
            self.close()
            raise
        except Exception:
            self.close()
            raise WebLoginError("扫码登录未完成，请检查网络或重新下载完整发布包后重试。") from None
