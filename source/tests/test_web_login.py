"""Isolated official web-login tests: synthetic cookies and fake HTTP only."""

import builtins
import http.cookiejar
import io
from pathlib import Path
import unittest
from unittest import mock

import requests

import bilibili_web_login as web


QR_URL = "https://account.bilibili.com/h5-app/passport/login/scan?key=synthetic-qr-secret"
QR_KEY = "synthetic-poll-secret"
COOKIE_VALUE = "synthetic-session-secret"


def cookie(domain=".bilibili.com", name="SESSDATA", value=COOKIE_VALUE):
    return http.cookiejar.Cookie(
        version=0, name=name, value=value, port=None, port_specified=False,
        domain=domain, domain_specified=True, domain_initial_dot=domain.startswith("."),
        path="/", path_specified=True, secure=True, expires=None, discard=True,
        comment=None, comment_url=None, rest={"HttpOnly": None},
    )


class FakeClock:
    def __init__(self):
        self.now = 0

    def __call__(self):
        return self.now

    def sleep(self, seconds):
        self.now += seconds


class FakeResponse:
    status_code = 200

    def __init__(self, data):
        self.data = data
        self.closed = False

    def json(self):
        return {"code": 0, "data": self.data}

    def close(self):
        self.closed = True


class FakeHttp:
    def __init__(self, *, qr_url=QR_URL, statuses=(86101, 86090, 0),
                 logged_in=True, cookies=None, network_error=None):
        self.headers = {}
        self.cookies = requests.cookies.RequestsCookieJar()
        self.qr_url = qr_url
        self.statuses = list(statuses)
        self.logged_in = logged_in
        self.pending_cookies = [cookie()] if cookies is None else cookies
        self.network_error = network_error
        self.calls = []
        self.responses = []
        self.closed = False

    def get(self, url, **kwargs):
        self.calls.append((url, kwargs))
        if self.network_error:
            raise self.network_error
        if url == web.GENERATE_URL:
            data = {"url": self.qr_url, "qrcode_key": QR_KEY}
        elif url == web.POLL_URL:
            code = self.statuses.pop(0) if self.statuses else 86101
            if code == 0:
                for item in self.pending_cookies:
                    self.cookies.set_cookie(item)
            data = {"code": code}
        elif url == web.NAV_URL:
            data = {"isLogin": self.logged_in}
        else:
            raise AssertionError("Unexpected endpoint")
        response = FakeResponse(data)
        self.responses.append(response)
        return response

    def close(self):
        self.closed = True


class WebLoginTests(unittest.TestCase):
    def setUp(self):
        # Any accidental real requests call makes the test fail immediately.
        self.network_guard = mock.patch.object(
            requests.sessions.Session, "request", side_effect=AssertionError("No network allowed")
        )
        self.network_guard.start()
        self.addCleanup(self.network_guard.stop)
        self.rendered_paths = []

        def render(url, path, write):
            self.rendered_paths.append(path)
            path.write_bytes(web.PNG_HEADER + b"synthetic-QR-image")

        self.renderer = mock.patch.object(web, "_render_qr", side_effect=render)
        self.renderer.start()
        self.addCleanup(self.renderer.stop)

    def session(self, http=None, **kwargs):
        self.http = http or FakeHttp()
        self.clock = FakeClock()
        session = web.WebQrLoginSession(
            session_factory=lambda: self.http,
            clock=self.clock, sleep=kwargs.pop("sleep", self.clock.sleep), **kwargs,
        )
        self.addCleanup(session.close)
        return session

    def assert_cleaned(self, session):
        self.assertTrue(self.http.closed)
        self.assertEqual(list(self.http.cookies), [])
        self.assertIsNone(session._temporary)
        for path in self.rendered_paths:
            self.assertFalse(path.parent.exists())

    def assert_safe_error(self, error):
        for sensitive in (QR_URL, QR_KEY, COOKIE_VALUE, "https://", "server-secret"):
            self.assertNotIn(sensitive, str(error))

    def test_confirmed_login_exports_only_bilibili_cookies_and_context_erases_files(self):
        client = FakeHttp(cookies=[
            cookie(), cookie("api.bilibili.com", "allowed", "yes"),
            cookie("example.com", "foreign", "foreign-secret"),
            cookie("bilibili.com.evil.example", "spoof", "spoof-secret"),
        ])
        session = self.session(client)
        messages, displayed = [], []
        with session:
            path = session.login(write=messages.append, show_qr=displayed.append)
            self.assertIsInstance(path, Path)
            self.assertTrue(path.is_file())
            self.assertEqual(displayed, self.rendered_paths)
            self.assertEqual(displayed[0].suffix, ".png")
            self.assertNotEqual(path, displayed[0])
            jar = http.cookiejar.MozillaCookieJar()
            jar.load(str(path), ignore_discard=True)
            self.assertEqual({item.domain for item in jar}, {".bilibili.com", "api.bilibili.com"})
            self.assertEqual({item.name for item in jar}, {"SESSDATA", "allowed"})
            self.assertTrue(self.http.closed)
            self.assertEqual(list(self.http.cookies), [])
            for message in messages:
                self.assert_safe_error(message)
        self.assertFalse(path.exists())
        self.assert_cleaned(session)
        self.assertTrue(all(response.closed for response in client.responses))
        self.assertTrue(all(call[1]["allow_redirects"] is False for call in client.calls))

    def test_timeout_cleans_qr_and_http_session_without_credentials(self):
        session = self.session(FakeHttp(statuses=(86101,)), timeout=4)
        with self.assertRaisesRegex(web.WebLoginError, "超时") as caught:
            session.login(write=lambda _: None)
        self.assert_safe_error(caught.exception)
        self.assertEqual(self.clock.now, 4)
        self.assert_cleaned(session)

    def test_keyboard_cancel_cleans_qr_and_any_credentials(self):
        session = self.session(sleep=mock.Mock(side_effect=KeyboardInterrupt))
        with self.assertRaises(web.WebLoginCancelled) as caught:
            session.login(write=lambda _: None)
        self.assert_safe_error(caught.exception)
        self.assert_cleaned(session)

    def test_false_nav_login_is_rejected_even_after_phone_confirmation(self):
        session = self.session(FakeHttp(statuses=(0,), logged_in=False))
        with self.assertRaisesRegex(web.WebLoginError, "尚未确认") as caught:
            session.login(write=lambda _: None)
        self.assert_safe_error(caught.exception)
        self.assert_cleaned(session)

    def test_missing_session_cookie_is_not_reported_as_login_success(self):
        session = self.session(FakeHttp(statuses=(0,), cookies=[cookie(name="buvid3")]))
        with self.assertRaisesRegex(web.WebLoginError, "未取得有效"):
            session.login(write=lambda _: None)
        self.assert_cleaned(session)

    def test_untrusted_qr_destinations_are_never_rendered_or_opened(self):
        for url in (
            "https://account.bilibili.com.evil.example/scan?key=server-secret",
            "https://evil.example/scan", "http://account.bilibili.com/scan",
            "https://user:server-secret@account.bilibili.com/scan",
            "https://account.bilibili.com:8443/scan",
        ):
            with self.subTest(url=url):
                session = self.session(FakeHttp(qr_url=url))
                display = mock.Mock()
                with self.assertRaises(web.WebLoginError) as caught:
                    session.login(write=lambda _: None, show_qr=display)
                self.assert_safe_error(caught.exception)
                display.assert_not_called()
                self.assert_cleaned(session)
        self.assertEqual(self.rendered_paths, [])

    def test_request_failure_message_does_not_disclose_key_or_response(self):
        failure = requests.RequestException("server-secret " + QR_URL + QR_KEY + COOKIE_VALUE)
        session = self.session(FakeHttp(network_error=failure))
        with self.assertRaises(web.WebLoginError) as caught:
            session.login(write=lambda _: None)
        self.assert_safe_error(caught.exception)
        self.assertIsNone(caught.exception.__cause__)
        self.assert_cleaned(session)

    def test_qr_expiry_does_not_poll_or_verify_after_expiry(self):
        session = self.session(FakeHttp(statuses=(86038,)))
        with self.assertRaisesRegex(web.WebLoginError, "已失效"):
            session.login(write=lambda _: None)
        self.assertEqual([call[0] for call in self.http.calls], [web.GENERATE_URL, web.POLL_URL])
        self.assert_cleaned(session)

    def test_cookie_line_break_cannot_inject_extra_cookie_file_rows(self):
        session = self.session(FakeHttp(statuses=(0,), cookies=[cookie(value="secret\nforged-row")]))
        with self.assertRaisesRegex(web.WebLoginError, "凭据格式异常"):
            session.login(write=lambda _: None)
        self.assert_cleaned(session)

    def test_downloader_failure_still_cleans_temporary_credentials(self):
        session = self.session(FakeHttp(statuses=(0,)))
        with self.assertRaisesRegex(RuntimeError, "download stopped"):
            with session:
                path = session.login(write=lambda _: None)
                raise RuntimeError("download stopped")
        self.assertFalse(path.exists())
        self.assert_cleaned(session)
        session.close()

    def test_locked_qr_image_cannot_leave_cookie_file_behind(self):
        session = self.session(FakeHttp(statuses=(0,)))
        messages = []
        path = session.login(write=messages.append)
        temporary = session._temporary

        def image_locked():
            self.assertFalse(path.exists(), "Cookie file must be removed before directory cleanup")
            raise PermissionError("login.png locked: server-secret")

        with mock.patch.object(temporary, "cleanup", side_effect=image_locked):
            session.close()
        self.assertFalse(path.exists())
        self.assertTrue(any("凭据已清理" in message for message in messages))
        for message in messages:
            self.assert_safe_error(message)
        # Closing the viewer allows a later idempotent cleanup attempt.
        session.close()
        self.assertFalse(self.rendered_paths[0].parent.exists())

    def test_qr_component_failure_is_safe_and_cleans_up(self):
        session = self.session()
        with mock.patch.object(web, "_render_qr", side_effect=ImportError("server-secret")):
            with self.assertRaises(web.WebLoginError) as caught:
                session.login(write=lambda _: None)
        self.assert_safe_error(caught.exception)
        self.assert_cleaned(session)


class QrRuntimeTests(unittest.TestCase):
    def test_runtime_self_check_uses_only_fixed_text_and_memory(self):
        original_import = builtins.__import__

        def without_pillow(name, *args, **kwargs):
            if name == "PIL" or name.startswith("PIL.") or name == "qrcode.image.pil":
                raise ImportError("Pillow is excluded from the application runtime")
            return original_import(name, *args, **kwargs)

        with mock.patch.object(requests.sessions.Session, "request", side_effect=AssertionError("No network")), \
                mock.patch.object(web.tempfile, "TemporaryDirectory", side_effect=AssertionError("No files")), \
                mock.patch("builtins.__import__", side_effect=without_pillow):
            self.assertTrue(web.qr_runtime_self_check())

    def test_pure_png_output_is_decodable_without_image_file_or_pillow(self):
        import png

        buffer = io.BytesIO()
        web._save_png(web._qr_code("bilibili-offline-png-test"), buffer)
        self.assertTrue(buffer.getvalue().startswith(web.PNG_HEADER))
        width, height, rows, information = png.Reader(bytes=buffer.getvalue()).read()
        self.assertEqual(width, height)
        self.assertGreater(width, 0)
        self.assertEqual(len(list(rows)), height)
        self.assertTrue(information["greyscale"])

    def test_runtime_self_check_returns_false_when_qr_support_missing(self):
        with mock.patch.object(web, "_qr_code", side_effect=ImportError("synthetic dependency failure")):
            self.assertFalse(web.qr_runtime_self_check())


if __name__ == "__main__":
    unittest.main()
