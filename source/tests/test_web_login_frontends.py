"""Windows QR login is opt-in, forwards only a path, and always closes."""

import io
import json
import tempfile
import unittest
from contextlib import ExitStack, redirect_stdout
from pathlib import Path
from unittest import mock

import bilibili_ytdlp_windows as windows
from download_controls import ProcessResult
from download_options import Part, PartCatalog, PartSelection


FRONTENDS = (windows,)
URL = "https://www.bilibili.com/video/BV1cb411V7Lm"


class WebQrFrontendTests(unittest.TestCase):
    def test_menu_accepts_s_without_starting_login_or_changing_numbered_choices(self):
        browser = {"id": "chrome", "app": "Chrome", "label": "Chrome"}
        for app in FRONTENDS:
            with self.subTest(platform=app.__name__), mock.patch.object(
                app, "available_browsers", return_value=[browser]
            ), mock.patch("builtins.input", return_value="S"), mock.patch.object(
                app, "WebQrLoginSession"
            ) as session, redirect_stdout(io.StringIO()) as output:
                self.assertEqual(app.choose_login_source()["id"], "web_qr")
                session.assert_not_called()
                text = output.getvalue()
                self.assertIn("S. 网页扫码登录（推荐，当前会话）", text)
                self.assertIn("2. Chrome", text)

    def test_qr_commands_pass_only_cookie_path_and_disable_browser_extraction(self):
        for app in FRONTENDS:
            with self.subTest(platform=app.__name__):
                command = app.build_common_command("cookiefile:/temporary/session.txt", "ffmpeg")
                self.assertIn("--no-cookies-from-browser", command)
                self.assertNotIn("--cookies-from-browser", command)
                self.assertEqual(command[command.index("--cookies") + 1], "/temporary/session.txt")
                self.assertNotIn("cookiefile:", " ".join(command))
                self.assertNotIn("SESSDATA", " ".join(command))

    def test_anonymous_and_browser_commands_never_create_web_login_sessions(self):
        for app in FRONTENDS:
            with self.subTest(platform=app.__name__), mock.patch.object(app, "WebQrLoginSession") as session:
                anonymous = app.build_common_command(None, "ffmpeg")
                browser = app.build_common_command("chrome", "ffmpeg")
                self.assertNotIn("--cookies", anonymous)
                self.assertNotIn("--cookies", browser)
                self.assertIn("--cookies-from-browser", browser)
                session.assert_not_called()

    def _patch_main(self, app, stack, output, *, decision="start", result=None):
        catalog = PartCatalog("test", (Part(1, "part"),), URL, URL, 1)
        selection = PartSelection(catalog, (1,), "current")
        values = {
            "OUTPUT_DIR": output,
            "ensure_runtime": "ffmpeg",
            "choose_login_source": dict(app.WEB_QR_SOURCE),
            "prompt_video_url": URL,
            "fetch_part_catalog": catalog,
            "choose_part_selection": selection,
            "choose_output_plan": app.DownloadOutputs(True, "none", False),
            "choose_quality": "1",
            "choose_combined_audio_quality": "1",
            "confirm_download_plan": decision,
        }
        for name, value in values.items():
            if name == "OUTPUT_DIR":
                stack.enter_context(mock.patch.object(app, name, value))
            else:
                stack.enter_context(mock.patch.object(app, name, return_value=value))
        session = mock.Mock()
        session.login.return_value = output / "private-session.txt"
        stack.enter_context(mock.patch.object(app, "WebQrLoginSession", return_value=session))
        offer = stack.enter_context(mock.patch.object(app, "offer_browser_login"))
        run = stack.enter_context(mock.patch.object(
            app, "run_process_with_pause", return_value=result or ProcessResult(0, False)
        ))
        stack.enter_context(mock.patch.object(app.subprocess, "run"))
        if app is windows:
            stack.enter_context(mock.patch.object(app, "open_output_directory"))
        return session, offer, run

    def test_successful_download_uses_session_cookie_path_then_closes(self):
        for app in FRONTENDS:
            with self.subTest(platform=app.__name__), tempfile.TemporaryDirectory() as temporary, ExitStack() as stack:
                output = Path(temporary)
                session, offer, run = self._patch_main(app, stack, output)
                with redirect_stdout(io.StringIO()) as text:
                    self.assertEqual(app.main(), 0)
                session.login.assert_called_once_with(write=print, show_qr=app.show_login_qr)
                session.close.assert_called_once_with()
                offer.assert_not_called()
                command = run.call_args.args[0]
                self.assertEqual(command[command.index("--cookies") + 1], str(session.login.return_value))
                self.assertIn("--no-cookies-from-browser", command)
                self.assertNotIn("private-session.txt", text.getvalue())

    def test_confirmation_quit_and_download_cancel_both_close_session(self):
        for app in FRONTENDS:
            for decision, result in (("quit", ProcessResult(0, False)), ("start", ProcessResult(130, True))):
                with self.subTest(platform=app.__name__, decision=decision), tempfile.TemporaryDirectory() as temporary, ExitStack() as stack:
                    session, _, run = self._patch_main(app, stack, Path(temporary), decision=decision, result=result)
                    with redirect_stdout(io.StringIO()):
                        self.assertEqual(app.main(), 0)
                    session.close.assert_called_once_with()
                    if decision == "quit":
                        run.assert_not_called()

    def test_login_error_cancellation_eof_and_keyboard_interrupt_close_session(self):
        for app in FRONTENDS:
            for error, expected in ((app.WebLoginError("连接失败"), 1), (app.WebLoginCancelled("已取消"), 0), (EOFError(), 0), (KeyboardInterrupt(), 0)):
                with self.subTest(platform=app.__name__, error=type(error).__name__), tempfile.TemporaryDirectory() as temporary, ExitStack() as stack:
                    session, offer, run = self._patch_main(app, stack, Path(temporary))
                    session.login.side_effect = error
                    with redirect_stdout(io.StringIO()):
                        self.assertEqual(app.main(), expected)
                    session.close.assert_called_once_with()
                    offer.assert_not_called()
                    run.assert_not_called()

    def test_eof_after_login_and_download_failure_close_session(self):
        for app in FRONTENDS:
            for stage in ("eof", "failure"):
                with self.subTest(platform=app.__name__, stage=stage), tempfile.TemporaryDirectory() as temporary, ExitStack() as stack:
                    session, _, _ = self._patch_main(app, stack, Path(temporary), result=ProcessResult(4, False))
                    if stage == "eof":
                        stack.enter_context(mock.patch.object(app, "prompt_video_url", side_effect=EOFError))
                    with redirect_stdout(io.StringIO()):
                        self.assertEqual(app.main(), 0 if stage == "eof" else 1)
                    session.close.assert_called_once_with()

    def test_unexpected_download_exception_also_closes_session(self):
        for app in FRONTENDS:
            with self.subTest(platform=app.__name__), tempfile.TemporaryDirectory() as temporary, ExitStack() as stack:
                session, _, run = self._patch_main(app, stack, Path(temporary))
                run.side_effect = ValueError("unexpected local failure")
                with redirect_stdout(io.StringIO()), self.assertRaises(ValueError):
                    app.main()
                session.close.assert_called_once_with()

    def test_cleanup_error_is_reported_and_never_returns_success(self):
        for app in FRONTENDS:
            with self.subTest(platform=app.__name__), tempfile.TemporaryDirectory() as temporary, ExitStack() as stack:
                session, _, _ = self._patch_main(app, stack, Path(temporary), decision="quit")
                session.close.side_effect = app.WebLoginError("请关闭二维码预览窗口后重试。")
                with redirect_stdout(io.StringIO()) as output:
                    self.assertEqual(app.main(), 1)
                self.assertIn("临时登录清理失败", output.getvalue())

    def test_qr_failure_hint_does_not_mislabel_session_as_anonymous(self):
        for app in FRONTENDS:
            with self.subTest(platform=app.__name__), redirect_stdout(io.StringIO()) as output:
                app.show_failure_hint("cookiefile:/temporary/session.txt")
            self.assertIn("网页扫码登录会话", output.getvalue())
            self.assertNotIn("当前为匿名模式", output.getvalue())

    def test_self_test_fails_when_bundled_qr_png_runtime_is_incomplete(self):
        for app in FRONTENDS:
            with self.subTest(platform=app.__name__), mock.patch.object(
                app, "ensure_runtime", return_value="ffmpeg"
            ), mock.patch.object(app, "qr_runtime_self_check", return_value=False), mock.patch.object(
                app.subprocess, "run", side_effect=[
                    mock.Mock(returncode=0, stdout="2026.08.19\n"),
                    mock.Mock(returncode=0, stdout="ffmpeg version 7.1\n"),
                ]
            ), redirect_stdout(io.StringIO()) as output:
                self.assertEqual(app.run_self_test(), 1)
            report = json.loads(output.getvalue())
            self.assertFalse(report["qr_png_runtime_ok"])
            self.assertFalse(report["ok"])

    def test_png_viewer_failure_keeps_terminal_qr_available(self):
        with mock.patch.dict(windows.os.environ, {}, clear=True), mock.patch.object(
            windows.os, "startfile", side_effect=OSError("unavailable"), create=True
        ), redirect_stdout(io.StringIO()) as output:
            windows.show_login_qr(Path("qr.png"))
        self.assertIn("终端中的二维码", output.getvalue())


if __name__ == "__main__":
    unittest.main()
